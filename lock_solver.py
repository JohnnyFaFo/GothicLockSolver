"""Решатель замков Gothic: штифты на шкале, матрица влияния, границы пазух."""



from __future__ import annotations



from collections import deque

from dataclasses import dataclass, field



SLOT_COUNT = 7

MAX_SEARCH_STEPS = 60





@dataclass

class OrderedStep:

    plate: int

    game_direction: str

    game_arrow: str

    button_direction: int





@dataclass

class GroupedStep:

    plate: int

    game_direction: str

    game_arrow: str

    button_direction: int

    count: int





@dataclass

class SimulationLogEntry:

    step_number: int

    success: bool

    message: str

    positions_before: list[int]

    positions_after: list[int] | None = None





@dataclass

class SimulationResult:

    success: bool

    logs: list[SimulationLogEntry] = field(default_factory=list)

    final_positions: list[int] | None = None

    failed_at_step: int | None = None





@dataclass

class SolveResult:

    success: bool

    moves: list[int] | None = None

    ordered_steps: list[OrderedStep] = field(default_factory=list)

    simulation: SimulationResult | None = None

    message: str = ""





def _max_offset(slot_count: int = SLOT_COUNT) -> int:

    return slot_count // 2





def _in_bounds(position: int, slot_count: int = SLOT_COUNT) -> bool:

    limit = _max_offset(slot_count)

    return -limit <= position <= limit





def _button_label(button_direction: int) -> tuple[str, str]:

    if button_direction > 0:

        return "right", "→"

    return "left", "←"





def _format_position(position: int) -> str:

    if position == 0:

        return "center (0)"

    if position > 0:

        return f"+{position} right"

    return f"{position} left"





def _format_positions(positions: list[int]) -> str:

    return ", ".join(f"Pin{i + 1}:{_format_position(value)}" for i, value in enumerate(positions))





def _apply_button_press(

    pin_positions: list[int],

    influence_matrix: list[list[int]],

    plate_index: int,

    button_direction: int,

    slot_count: int,

) -> tuple[list[int] | None, list[int], list[str]]:

    """

    pin_positions — положение каждого штифта на неподвижной шкале (-3..+3).

    influence_matrix[row][col] — на сколько сдвигается пластина row,

    если на пластине col один раз нажать ВПРАВО в игре.

    Нажатие ВЛЕВО даёт противоположный сдвиг пластины.

    Штифт на шкале смещается противоположно своей пластине.

    """

    changes: list[int] = []

    errors: list[str] = []



    for row, position in enumerate(pin_positions):

        plate_delta = button_direction * influence_matrix[row][plate_index]

        delta = -plate_delta

        changes.append(delta)

        new_position = position + delta

        if not _in_bounds(new_position, slot_count):

            errors.append(

                f"Pin {row + 1}: {_format_position(position)} "

                f"+ ({delta:+d}) = {new_position} — beyond 7 slots"

            )



    if errors:

        return None, changes, errors



    new_positions = [position + change for position, change in zip(pin_positions, changes)]

    return new_positions, changes, errors





def collapse_steps(ordered_steps: list[OrderedStep]) -> list[GroupedStep]:

    if not ordered_steps:

        return []



    groups: list[GroupedStep] = []

    current = GroupedStep(

        plate=ordered_steps[0].plate,

        game_direction=ordered_steps[0].game_direction,

        game_arrow=ordered_steps[0].game_arrow,

        button_direction=ordered_steps[0].button_direction,

        count=1,

    )



    for step in ordered_steps[1:]:

        if step.plate == current.plate and step.button_direction == current.button_direction:

            current.count += 1

        else:

            groups.append(current)

            current = GroupedStep(

                plate=step.plate,

                game_direction=step.game_direction,

                game_arrow=step.game_arrow,

                button_direction=step.button_direction,

                count=1,

            )



    groups.append(current)

    return groups





def _make_step(plate_index: int, button_direction: int) -> OrderedStep:

    game_direction, game_arrow = _button_label(button_direction)

    return OrderedStep(

        plate=plate_index + 1,

        game_direction=game_direction,

        game_arrow=game_arrow,

        button_direction=button_direction,

    )





def simulate_solution(

    initial_positions: list[int],

    influence_matrix: list[list[int]],

    ordered_steps: list[OrderedStep],

    target_positions: list[int] | None = None,

    slot_count: int = SLOT_COUNT,

) -> SimulationResult:

    if target_positions is None:

        target_positions = [0] * len(initial_positions)



    positions = initial_positions[:]

    logs: list[SimulationLogEntry] = []



    if not ordered_steps:

        success = positions == target_positions

        logs.append(

            SimulationLogEntry(

                step_number=0,

                success=success,

                message="Initial position already matches the goal."

                if success

                else f"Goal: {_format_positions(target_positions)}",

                positions_before=positions[:],

                positions_after=positions[:],

            )

        )

        return SimulationResult(success=success, logs=logs, final_positions=positions)



    logs.append(

        SimulationLogEntry(

            step_number=0,

            success=True,

            message=f"Start: {_format_positions(positions)}",

            positions_before=positions[:],

            positions_after=positions[:],

        )

    )



    for index, step in enumerate(ordered_steps, start=1):

        before = positions[:]

        new_positions, changes, errors = _apply_button_press(

            positions,

            influence_matrix,

            step.plate - 1,

            step.button_direction,

            slot_count,

        )



        if new_positions is None:

            detail = "; ".join(errors)

            logs.append(

                SimulationLogEntry(

                    step_number=index,

                    success=False,

                    message=(

                        f"Step {index}: press {step.game_arrow} "

                        f"({step.game_direction}) on {plate_label(step.plate)}. "

                        f"ERROR — {detail}"

                    ),

                    positions_before=before,

                    positions_after=None,

                )

            )

            return SimulationResult(

                success=False,

                logs=logs,

                final_positions=before,

                failed_at_step=index,

            )



        positions = new_positions

        change_text = ", ".join(

            f"P{row + 1}:{delta:+d}" for row, delta in enumerate(changes) if delta != 0

        ) or "no shifts"

        logs.append(

            SimulationLogEntry(

                step_number=index,

                success=True,

                message=(

                    f"Step {index}: {step.game_arrow} ({step.game_direction}) "

                    f"on {plate_label(step.plate)}. Changes: {change_text}. "

                    f"Result: {_format_positions(positions)}"

                ),

                positions_before=before,

                positions_after=positions[:],

            )

        )



    success = positions == target_positions

    if not success:

        logs.append(

            SimulationLogEntry(

                step_number=len(ordered_steps) + 1,

                success=False,

                message=(

                    f"All steps done but goal not reached. "

                    f"Got: {_format_positions(positions)}. "

                    f"Need: {_format_positions(target_positions)}"

                ),

                positions_before=positions[:],

                positions_after=positions[:],

            )

        )

        return SimulationResult(

            success=False,

            logs=logs,

            final_positions=positions,

            failed_at_step=len(ordered_steps),

        )



    logs.append(

        SimulationLogEntry(

            step_number=len(ordered_steps) + 1,

            success=True,

            message="Simulation OK: all pins centered.",

            positions_before=positions[:],

            positions_after=positions[:],

        )

    )

    return SimulationResult(success=True, logs=logs, final_positions=positions)





def plate_label(plate_number: int) -> str:

    return f"plate {plate_number}"





def _search_ordered_solution(

    initial_positions: list[int],

    influence_matrix: list[list[int]],

    target_positions: list[int],

    slot_count: int,

) -> list[OrderedStep] | None:

    plate_count = len(initial_positions)

    start = tuple(initial_positions)

    goal = tuple(target_positions)



    if start == goal:

        return []



    actions = [

        (plate_index, button_direction)

        for plate_index in range(plate_count)

        for button_direction in (1, -1)

    ]

    queue: deque[tuple[tuple[int, ...], list[OrderedStep]]] = deque([(start, [])])

    visited = {start}



    while queue:

        positions, path = queue.popleft()

        if len(path) >= MAX_SEARCH_STEPS:

            continue



        for plate_index, button_direction in actions:

            next_positions, _, errors = _apply_button_press(

                list(positions),

                influence_matrix,

                plate_index,

                button_direction,

                slot_count,

            )

            if next_positions is None:

                continue



            next_state = tuple(next_positions)

            if next_state in visited:

                continue



            next_path = path + [_make_step(plate_index, button_direction)]



            if next_state == goal:

                return next_path



            visited.add(next_state)

            queue.append((next_state, next_path))



    return None





def _steps_to_moves(ordered_steps: list[OrderedStep], plate_count: int) -> list[int]:

    moves = [0] * plate_count

    for step in ordered_steps:

        moves[step.plate - 1] += step.button_direction

    return moves





def solve_lock(

    initial_positions: list[int],

    influence_matrix: list[list[int]],

    target_positions: list[int] | None = None,

    slot_count: int = SLOT_COUNT,

) -> SolveResult:

    plate_count = len(initial_positions)

    if plate_count == 0:

        return SolveResult(False, message="At least one plate is required.")



    if len(influence_matrix) != plate_count or any(

        len(row) != plate_count for row in influence_matrix

    ):

        return SolveResult(False, message="Influence matrix must be square N×N.")



    if target_positions is None:

        target_positions = [0] * plate_count

    elif len(target_positions) != plate_count:

        return SolveResult(False, message="Target positions must match plate count.")



    if any(not _in_bounds(value, slot_count) for value in initial_positions):

        return SolveResult(False, message="Initial positions are outside the 7 slots.")



    if any(not _in_bounds(value, slot_count) for value in target_positions):

        return SolveResult(False, message="Target positions are outside the 7 slots.")



    ordered_steps = _search_ordered_solution(

        initial_positions,

        influence_matrix,

        target_positions,

        slot_count,

    )

    if ordered_steps is None:

        return SolveResult(

            False,

            message=(

                "Could not open the lock without hitting slot boundaries. "

                "Check initial positions and influence matrix."

            ),

        )



    simulation = simulate_solution(

        initial_positions,

        influence_matrix,

        ordered_steps,

        target_positions,

        slot_count,

    )

    if not simulation.success:

        return SolveResult(

            False,

            ordered_steps=ordered_steps,

            simulation=simulation,

            message="Solution failed simulation. See log.",

        )



    moves = _steps_to_moves(ordered_steps, plate_count)

    return SolveResult(

        True,

        moves=moves,

        ordered_steps=ordered_steps,

        simulation=simulation,

        message="Solution found and verified by simulator.",

    )


