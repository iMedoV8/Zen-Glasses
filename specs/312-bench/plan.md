> **In short.** Use the brain's recognition loader, a temporary memory database and the existing assistant.

# Plan

Read the face-checked CORe50 lists with the existing split reader. Use seed 0 to choose fixed cup pictures from the check list and resize them to 640 pixels on their long side. Teach a cup from the teaching list. Run the brain's perception pipeline on the loaded pictures. The timed loop excludes reading and resizing the pictures.

For reminders, replay one taught picture at the brain's frame rate. Start each trial with fresh tracking and a pending reminder from the temporary database. Include the tracking and reminder engine's wait before building the real reminder message. Use the assistant's typed entry point with cloud disabled. Record peak resident memory in decimal MB and record whether the brain's face models loaded.

- **Privacy rules touched.** None. There is no camera capture or person picture. Nothing leaves the laptop.
- **Experiment rules touched.** Repeatability. Save the config, seed, commit, device, selected picture paths and raw timings. Use the check and teaching splits.
- **Speed targets touched.** The first `make bench` run measures live processing, reminder message creation, typed word-rule replies and peak memory. Teaching supplies the example for the reminder. Teaching time, phone and display latency, spoken replies, ask and rung training are outside this run.
