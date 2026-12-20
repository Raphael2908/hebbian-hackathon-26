"""Our bench in the simulator: RUA's MuJoCo fixture, plus a part for the arm to hold.

Don't run this directly. Use:  ./scripts/sim.sh bench

It loads RUA's fixture from its checkout and changes three things:

- The scene is scripts/sim_bench.xml. It adds a holder, a part, and an invisible
  "hand" that stands in for the engineer.
- The part's position is written to SIM_DIR/part.json ten times a second, so a
  script can check whether the arm really holds it.
- It obeys one command at a time, written as JSON to SIM_DIR/command.json:
      {"do": "give", "position_mm": [x, y, z], "quaternion_wxyz": [w, x, y, z]}
          the hand carries the part to that pose and keeps holding it there
      {"do": "let_go"}      the hand lets go, as the engineer does once the jaws grip
      {"do": "push", "force_newtons": [0, 0, -1], "seconds": 2}
          a steady push on the part, like pressing on it with the iron
      {"do": "reset"}       the part goes back on the holder

projectx/hold/bench_sim.py sends these commands.
"""

import json
import os
import sys
from pathlib import Path

SCENE = Path(__file__).with_name("sim_bench.xml")

# RUA's fixture modules import each other by bare name, so its folder goes on the path.
sys.path.insert(0, os.environ["RUA_SIM_FIXTURE"])

import run  # noqa: E402
import settings  # noqa: E402
from mujoco_runtime import mujoco  # noqa: E402


class BenchSettings(settings.MujocoSettings):
    environment: Path = SCENE


def serve_with_part(model, data, arms, socket_directory, *, after_step=None, **options):
    """RUA's serve_plants, plus the part's position file and the commands."""
    folder = Path(socket_directory).parent
    part_file, command_file = folder / "part.json", folder / "command.json"
    part = model.body("part").id
    joint = model.joint("part")
    position_at, speed_at = int(joint.qposadr[0]), int(joint.dofadr[0])
    start_pose = data.qpos[position_at : position_at + 7].copy()
    weld = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_EQUALITY, "hand_holds_part")
    welds = data.eq_active if hasattr(data, "eq_active") else model.eq_active
    last_write = -1.0
    push_until = 0.0

    def place(pose) -> None:
        data.qpos[position_at : position_at + 7] = pose
        data.qvel[speed_at : speed_at + 6] = 0
        data.mocap_pos[0], data.mocap_quat[0] = pose[:3], pose[3:]

    def obey(command: dict) -> None:
        nonlocal push_until
        match command["do"]:
            case "give":
                metres = [value / 1000 for value in command["position_mm"]]
                place([*metres, *command.get("quaternion_wxyz", [1, 0, 0, 0])])
                welds[weld] = 1
            case "let_go":
                welds[weld] = 0
            case "push":
                data.xfrc_applied[part, :3] = command["force_newtons"]
                push_until = data.time + float(command["seconds"])
            case "reset":
                welds[weld] = 0
                data.xfrc_applied[part] = 0
                push_until = 0.0
                place(start_pose)
            case other:
                raise ValueError(f"unknown command {other!r}")

    def step() -> None:
        nonlocal last_write, push_until
        if after_step is not None:
            after_step()
        if push_until and data.time >= push_until:
            data.xfrc_applied[part] = 0
            push_until = 0.0
        if data.time - last_write < 0.1:
            return
        last_write = data.time
        if command_file.exists():
            try:
                obey(json.loads(command_file.read_text()))
            except (ValueError, KeyError, TypeError) as error:
                print(f"sim_bench: ignored a bad command.json ({error})", file=sys.stderr)
            command_file.unlink(missing_ok=True)
        state = {
            "seconds": round(float(data.time), 2),
            "position_mm": [round(float(v) * 1000, 2) for v in data.xpos[part]],
            "quaternion_wxyz": [round(float(v), 4) for v in data.xquat[part]],
            "in_hand": bool(welds[weld]),
            "pushed": bool(push_until),
        }
        scratch = part_file.with_suffix(".tmp")
        scratch.write_text(json.dumps(state))
        scratch.replace(part_file)

    return real_serve_plants(model, data, arms, socket_directory, after_step=step, **options)


real_serve_plants = run.serve_plants
run.MujocoSettings = BenchSettings
run.serve_plants = serve_with_part

if __name__ == "__main__":
    run.command_line()
