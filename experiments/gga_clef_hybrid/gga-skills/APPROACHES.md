# Fundamental game approaches

Ten executable primitives support a 32-archetype recipe index. A starter is a building block with assumptions, not evidence that the whole game is solved. The coach selects, calibrates and edits controllers while the live game continues.

| Archetype | Starter | Required observation / extension |
| --- | --- | --- |
| precision_platformer | platform_jump | Estimate jump arc and landing intervals; edit before use for gaps. |
| scrolling_platformer | platform_jump | Account for camera motion; detect leading obstacles and gaps. |
| obstacle_runner | platform_jump | Calibrate approach distance, jump duration and cooldown. |
| vertical_climber | flap_band | Requires reachable-platform graph and landing search; altitude control alone is insufficient. |
| space_shooter | aim_retreat | Verify thrust/rotation versus screen-axis movement before selection. |
| twin_stick_shooter | aim_retreat | Separate aim, movement, firing and safe engagement range. |
| bullet_hell | dodge | Edit to predict projectile motion and collision corridors. |
| target_shooting | click_target | Calibrate aim, target timing and fire key. |
| sokoban | Custom planner required | Extract walls, boxes and goals; search pushes with deadlock checks in turns mode. |
| tetris | Custom planner required | Extract board and piece; enumerate placements and score holes, height and clears. |
| tile_matching | Custom planner required | Extract tile identities; enumerate legal swaps and evaluate matches before acting. |
| maze | grid_path | Calibrate visible grid, wall segmentation and step input. |
| top_down_racing | Custom planner required | Estimate track tangent, curvature, velocity and braking; requires custom steering controller. |
| lane_racing | lane_avoid | Calibrate lane centers and whether keys switch lanes or move continuously. |
| obstacle_racing | lane_avoid | Predict time to collision; add throttle/brake when required. |
| snake | grid_path | Requires distinguishable head and occupied body cells, no-reversal constraint and tail dynamics; edit before use. |
| enemy_avoidance | dodge | Track threat velocity and avoid trapping at walls. |
| wave_survival | aim_retreat | Combine threat avoidance, aiming, collection and cooldown management. |
| tower_defence | Custom planner required | Infer path, costs and tower coverage; plan affordable placements and upgrades. |
| resource_strategy | Custom planner required | Extract resources, costs and production; plan actions under a budget. |
| unit_deployment | Custom planner required | Estimate unit roles, costs, lanes and counter matchups; plan timed deployments. |
| breakout | paddle_follow | Calibrate paddle axis; add reflected ball intercept prediction when useful. |
| pong | paddle_follow | Calibrate controlled paddle and ball; predict wall bounces and intercept. |
| flappy_bird | flap_band | Detect next gap and edit target altitude; fixed band alone cannot navigate varying gaps. |
| projectile_launching | Custom planner required | Estimate gravity and launch response with bounded probes, then solve trajectory. |
| balancing | flap_band | Only altitude tapping is implemented; other balance controls need angle/velocity feedback. |
| physics_puzzle | Custom planner required | Infer objects and constraints; plan causal interventions with limited actions. |
| mining | collect_goal | Approach resources; add mining key, inventory and return-to-base decisions. |
| incremental_economy | click_target | Collect resources; purchases need explicit affordability and return-on-investment reasoning. |
| factory_management | Custom planner required | Model recipe dependencies, throughput and bottlenecks; plan placement and routing. |
| dungeon_crawler | grid_path | Navigate visible walls; add combat, doors, inventory and exploration memory. |
| exploration_collection | collect_goal | Track visited regions; switch to map planning around obstacles. |

The executable catalog also includes `merge_cycle` for unlimited-move 2048-like games. Limited-move puzzles should use deliberate turns and an explicit state model.

## Runtime adaptation

1. Observe controls, game state and mechanic assumptions.
2. Retrieve starter code and activate a calibrated skill immediately when appropriate.
3. Compare recent screenshots and visible progress; record `SKILL_REVIEW` evidence.
4. Keep, tune parameters, edit code, switch skill or stop.
5. Reassess after the change; the compiler dry run validates execution, not gameplay quality.

Reviews reset between games. Custom edits are kept in the active controller and returned to the coach, not silently published as trusted reusable skills. The new `hybrid` development mode lets the LLM supply a function menu and instructions, and CLEF choose in real time. This integration has local mocked-model validation; its gameplay quality and competition deployment remain unmeasured. See [HYBRID.md](clef/HYBRID.md).
