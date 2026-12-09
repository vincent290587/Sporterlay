# Sporterlay

A transparent, always-on-top HUD for indoor cycling that you can put over YouTube (or anything else).
It reads your smart trainer and heart-rate strap over **ANT+**, shows live data in a Zwift-style layout,
runs your planned **intervals.icu** workouts with **ERG mode**, and turns a **Zwift Click** into
virtual gears when you're not following a workout.

- Top bar: power (3 s avg by default) + ride average, W/kg, heart rate, cadence, speed, distance, moving time
- Workout panel: target watts in its zone colour, cadence target, time left in the interval, interval progress,
  the whole workout profile with your actual power drawn over it, and what's next
- Click-through: the overlay never steals clicks from the video
- Workout clock only runs while you pedal; ERG is released when the workout is paused, done, or in a free-ride step
- ERG soft start: ERG only engages once you've spun at ≥ 50 rpm for 3 s (until then the trainer rides like a flat
  road in your current gear), ramps from your power to the target over 5 s, and lets go again if cadence stays
  under 40 rpm for 2 s, so starting or restarting never means grinding against the full target.
  For steps with a cadence target the thresholds follow it (e.g. 40 / 35 rpm for a 50 rpm strength step)
- Stopping (e.g. for a drink) stops the workout clock at once; when you restart, the clock waits until ERG is
  back at the target ("Clock waits for ERG"), so the soft start never eats into the interval
- Virtual shifting (24 gears) whenever ERG isn't holding the power: Zwift Click or Ctrl+Alt+←/→
- Countdown beeps (3-2-1, then a high tone for harder or a low tone for easier) before each workout step change,
  plus a double blip 10 s before a hard effort
- W′ balance battery beside the top bar: how much of your anaerobic capacity is left, plus the predicted W′ balance over the workout
  (dashed line on the profile)
- Every ride is saved as a `.fit` file and uploaded to intervals.icu, paired with the planned workout
- Windows: the browser video pauses when you stop pedaling and resumes when you start again (Spotify is left
  alone), and Spotify's current track shows in the overlay when it changes
- Zwift on the same PC can use Sporterlay as its power meter, cadence sensor and heart-rate monitor (Direct Connect);
  MyWhoosh can use it for power and cadence
- A Wahoo KICKR Headwind fan follows your heart rate and W′: it speeds up the moment an interval starts and
  keeps cooling while your heart rate comes down

## Windows setup

### 1. Get the app
**Option A – run from source** (easiest to update): install Python 3.10+ from python.org,
copy this folder to the PC and double-click `run.bat` (first run installs dependencies).
`run_demo.bat` starts it with a simulated trainer so you can check the overlay without a dongle.

**Option B – single .exe**: double-click `build_exe.bat` on the PC → `dist\Sporterlay.exe`.
If the project is on GitHub, the *Build Windows exe* action builds it on every push to `main`
(download it from the run's *Artifacts*).

### 2. Dongle driver (once)
Sporterlay talks to the ANT+ stick through libusb. It works with the stick bound to **WinUSB** or to
**libusb-win32** (which other ANT+ software often installs, so leave it if it's already there).
If the status line says *"needs a USB driver"* or *"No ANT+ dongle found"* while it is plugged in:

1. Download [Zadig](https://zadig.akeo.ie/) and run it.
2. *Options → List All Devices*, pick **ANT USB-m Stick** (or ANTUSB2).
3. Target driver **WinUSB** → *Replace Driver*.

To undo it later: Device Manager → the stick → *Update driver / Roll back*.

Only one program can use the stick at a time: **close Zwift, TrainerRoad, Garmin Express** etc. before starting Sporterlay.

### 3. intervals.icu (once)
Tray icon (orange **S**) → **intervals.icu → Set API key…**. The key is at intervals.icu → Settings →
*Developer settings* (either the raw key or the base64 `API_KEY:<key>` token works).
FTP and weight are then taken from intervals.icu, and today's planned ride is loaded automatically at startup.
Planned rides for the next 7 days are listed in the same menu (*Refresh* after editing your calendar).
Workouts with a fixed FTP (`ftpOverride` in the export) use that FTP, as in Zwift.

### 4. Zwift Click v2 (once)
- The PC needs Bluetooth LE.
- The Click must have been **paired with the official Zwift app at least once**, otherwise it stays locked
  (the status line says so). Close Zwift / other apps so they don't hold the connection.
- Press a button on each pod to wake it. Sporterlay connects to every pod that's awake (about 10 s each).
  The left pod's connection carries both pods' buttons, so while it's connected the right one is ignored
  (no double shifts). With only the right pod awake you get its buttons only: press the left pod once.
- Default buttons (each action is confirmed briefly in the overlay's status line):

  | Left pod | Action | Right pod | Action |
  |---|---|---|---|
  | Shift | Shift easier | Shift | Shift harder |
  | ↑ / ↓ | Fan +10 % / −10 % (KICKR Headwind) | A | Pause / resume workout |
  | ← | Restart interval (twice quickly: previous) | B | Next interval |
  | → | ERG on / off | Y / Z | Workout targets +10 W / −10 W |

- **Rebind any button**, shift buttons included: tray → *Zwift Click buttons* → the button → an action
  (*Reset to defaults* undoes it all).
- **Button map**: Ctrl+Alt+M (or tray → *Zwift Click buttons* → *Show button map*) shows what every
  button does in the bottom-right corner of the overlay's screen. A pressed button lights up there, and
  the map also pops up for a few seconds after you rebind something.

### Peltroller remote (optional)
A knob-and-screen remote over Bluetooth LE. Turn it on with tray → **Extras → Peltroller remote (knob)**. Sporterlay finds it by its name and connects by itself.
- Push the button for the menu: **Target power**, **Gear**, **Fan** and **Iso cadence** are adjusted with the knob, and the remote's screen shows their value.
  **Pause / resume**, **Next interval**, **Restart interval**, **ERG on / off** and **Isokinetic on / off** run when picked.
  **Virtual world** starts or switches to the world you pick, or stops it.
- The top line on the remote shows what the last action did, otherwise power, heart rate and cadence.

### 5. Ride
1. Wake the trainer (pedal a few strokes) and put the HR strap on. It pairs with the first trainer/strap it hears.
2. Load a workout (intervals.icu menu, or *Local workout files*) — or none, to just ride and shift.
3. Start the YouTube video. The workout starts when you start pedaling.

Browser fullscreen (`F` on YouTube) is a borderless window on Windows, and the overlay re-asserts
"on top" every 2 s, so it should stay visible over it. If it ever doesn't, use theater mode (`T`) in a maximised window.

## Hotkeys (work while YouTube has focus)

| Keys | Action |
|---|---|
| Ctrl+Alt+P | Pause / resume workout |
| Ctrl+Alt+N | Next interval |
| Ctrl+Alt+B | Restart interval (press twice quickly: previous) |
| Ctrl+Alt+E | ERG on/off |
| Ctrl+Alt+↑ / ↓ | Workout targets ±10 W (reset in tray → Intensity) |
| Ctrl+Alt+→ / ← | Shift harder / easier |
| Ctrl+Alt+I | Isokinetic mode on/off (Tacx Neo) |
| Ctrl+Alt+M | Show / hide the Zwift Click button map |
| Ctrl+Alt+L | Unlock to move (drag) / resize (scroll wheel), press again to lock |
| Ctrl+Alt+H | Hide / show overlay |

Clicking the tray icon also hides/shows the overlay.

## Isokinetic mode (Tacx Neo)
Tray → **Isokinetic mode** or **Ctrl+Alt+I** switches the Neo to isokinetic: it holds your cadence at the target
and the resistance matches whatever force you put in, which is good for low-cadence force work or all-out
efforts. It overrides ERG and the gears. A loaded workout keeps running (its clock follows your pedaling, as
with ERG off), and switching it off goes back to ERG (with the soft start) or normal riding.
- Target cadence: tray → *Isokinetic cadence*, or the Click paddles / d-pad (±5 rpm) while the mode is on.
  The Neo works with a speed of 15–30 km/h, converted from the cadence using your real gear (`real_chainring` /
  `real_cog`, `wheel_m`), so in 50×17 the range is about 41–81 rpm. Use a smaller real gear for lower cadences.
- The overlay shows **ISO RPM** instead of the gear. The mode is never saved: Sporterlay always starts in ERG / normal.
- It uses Tacx's proprietary FE-C page 0xFC. Other trainers ignore it.

## Torque steps
A workout step written with a torque on intervals.icu, e.g. `- 300s 50Nm`, holds that torque at the cranks
whatever your cadence (any trainer with simulation mode, not only the Neo). Sporterlay sets the grade at which
turning the cranks takes 50 Nm in your real gear (tray → *Gear* → bike) and refreshes it as your speed changes,
so power goes up and down with cadence. ERG is off for those steps; the overlay shows **TORQUE … Nm**, and the
Click paddles change the torque by ±2 Nm for the rest of the workout.
- intervals.icu doesn't export torque to the .zwo (the step comes through without a target), so it's read from
  the workout text: each `- ` line is a step, and `5x …` repeats the steps below it up to the next blank line.
  If the steps in the text don't line up with the .zwo, the torque targets are left out (see the log).

## Virtual shifting
Outside ERG the trainer runs in simulation mode, and Sporterlay sets the slope from your speed and the
virtual gear so it feels like changing gear on a flat road (one gear ≈ 7 %, roughly +1 % slope at 30 km/h).
The SPEED shown is the virtual speed in that gear. Set `real_chainring` / `real_cog` in the settings file to
the gear your bike is actually in on the trainer (default 50×17); the starting gear matches it.
Rider + bike weight are sent to the trainer so its physics match.

If you swap bikes on the trainer, list them in the settings file and pick the one on the trainer in
tray → *Gear* (the virtual gear stays, so both bikes feel the same):
```json
"bikes": [
  {"name": "Road", "chainring": 52, "cog": 14, "weight_kg": 8.0},
  {"name": "Gravel", "chainring": 44, "cog": 14, "weight_kg": 9.9}
],
"bike": "Road"
```
The Zwift Cog counts as 14 teeth (18 on Elite trainers).

## Rides (.fit) and upload
Rides are recorded from the first pedal stroke and saved to `%APPDATA%\Sporterlay\activities` (tray →
*Rides → Open rides folder*). A ride ends 30 s after you stop once the workout is finished, after 10 min without
pedaling, when you quit, on *Reset ride*, or with *Rides → Save ride now*. Rides under 2 minutes are dropped.
While riding, samples go to a journal file first, so a crash loses nothing: the ride is saved at the next start.

With an intervals.icu API key, each ride is uploaded right away (laps = workout steps, paired with the planned
workout when it came from intervals.icu). If you're offline, it's kept in `activities\pending` and retried at the
next start. Toggle with *intervals.icu → Upload rides to intervals.icu*. Demo-mode rides are never uploaded.

When a ride ends, a **summary card** replaces the workout panel for 30 s (or until you pedal again):
normalized and average power, intensity, training load (TSS), kJ, heart rate, cadence, lowest W′ balance,
time in each zone, how much of the workout you rode within ±5 % of the target, and whether the upload worked.
It's also saved as a `.png` next to the `.fit`. *Rides → Show last ride summary* (or a Click button bound to
*Show / hide ride summary*) brings it back; *Rides → Ride summary when a ride ends* turns it off.

## FTP ramp test
Tray → *FTP ramp test*: 5 min warm-up, then ERG goes up 20 W every minute from about half your FTP. Ride until
you can't: when your cadence stays under 60 rpm for 5 s (or you press a Click button bound to *End ramp test*),
the ramp stops and a 5 min cool-down follows. Sporterlay doesn't compute the FTP itself: the ride is uploaded
intervals.icu estimates an **eFTP** for it. intervals.icu raises your FTP by itself when that eFTP beats it;
Sporterlay then re-reads the FTP (with *Use FTP, weight and W′ from intervals.icu* on) and the summary card shows
the result, e.g. "eFTP 287 W · FTP 270 → 287 W". Sporterlay never changes your FTP on intervals.icu. Needs an
intervals.icu API key and upload turned on; ramp tests in demo mode give no result.

## Second screen (phone / tablet)
Tray → *Second screen → Show the ride on a phone or tablet*, then *Address and QR code…*: scan the code (or type
the address, e.g. `http://192.168.1.75:8686/`) on a phone or tablet on the same Wi-Fi. Nothing to install: the
browser shows power, target, heart rate, cadence, speed, time, gear/ERG, W′, the interval and what's next, the
workout profile, messages and the ride summary card, updated 4 times a second, in portrait (phone on the bars)
or landscape (tablet). If Windows asks about network access the first time, allow private networks.
- **🔇 Beeps** plays the interval beeps on that device too (browsers need one tap before they may play sound).
- **⛶** goes full screen (Android; on iPhone, "Add to Home Screen" gives the same).
- Raise the device's screen timeout: a page served over plain HTTP on the home network isn't allowed to keep
  the screen on by itself.
- It reconnects by itself after a Wi-Fi drop or a Sporterlay restart. The port is `web_port` in `settings.json`.

**Hide the HUD**: tray → *HUD*: **Shown**, **Hidden** (no overlay or button map at all; beeps, fan, recording
and the second screen keep working), or **Hidden while a second screen is open** (the HUD comes back as soon
as the last page closes or the phone drops off the Wi-Fi). Ctrl+Alt+H still hides/shows it within that mode.

## Extras
- **Beeps**: tray → *Extras → Beeps before interval changes*.
- **W′ balance**: tray → *Extras → W′ balance gauge*. CP is your FTP; W′ (default 20 kJ) comes from intervals.icu
  with *Use FTP, weight and W′ from intervals.icu*, or tray → *W′…*. A warning shows when it drops under 25 %.
- **Auto-pause video** (Windows): tray → *Extras → Pause the browser video when I stop pedaling*. It waits 3 s
  (`autopause_delay_s`), only pauses after you've started riding, and only resumes a video it paused itself.
  It recognises Chrome, Edge, Firefox, Brave, Opera and Vivaldi. For another browser, add part of its app id
  (logged as "Media session found: app id …") to `autopause_apps` in `settings.json`.
- **Spotify now playing** (Windows): tray → *Extras → Spotify now playing*: off, when the track changes, or always.
- **Share with Zwift**: tray → *Extras → Share power, cadence and HR with Zwift*. In Zwift's pairing screen, pick
  **Sporterlay** for Power Source, Cadence and Heart Rate. Sporterlay keeps the ANT+ stick and the trainer: Zwift
  gets the raw values only and can't control anything, so ERG workouts and gears stay in Sporterlay, and Zwift's
  climbs don't change the resistance. The status line says "waiting for Zwift" until Zwift connects. If Windows
  asks whether to allow network access the first time, allow it on private networks (Zwift on the same PC works
  either way; Zwift on another device needs it).
  **MyWhoosh** works the same way for power and cadence. It doesn't accept heart rate from a network device, so
  pair your strap with MyWhoosh over Bluetooth if it supports it. If MyWhoosh hangs at "pairing in progress",
  restart MyWhoosh, remove Sporterlay from its devices and pair again.
- **Fan (Wahoo KICKR Headwind)**: tray → *Extras → Fan → Control the fan from HR and W′*. Close the Wahoo app
  first (the fan accepts one connection). Sporterlay puts the fan in manual mode and runs it at whichever asks
  for more: your heart rate, or how much of your W′ you've used. It speeds up at once, slows down at most every
  10 s, runs at 20 % or more while you ride, and turns off 60 s after you stop. The left pod's ↑ / ↓ add
  or take 10 % (until your next stop). The curves are in `fan.json` next to `settings.json` (tray →
  *Extras → Fan → Edit fan profile*), and changes apply within 2 s without a restart:
  - `hr`: `[bpm, fan %]` points, `wbal`: `[fraction of W′ used, fan %]` points, straight lines in between
  - `min` / `max` (% while riding), `step` (rounding), `min_hold_s` (slowing down), `off_after_stop_s`,
    `hr_smoothing_s`

## Workout library (ai_advise database)
Tray → **Workout library…** opens a browser for your ai_advise workout database: search by name, filter by
zone and length, sort by time/TSS/IF, and preview the profile before riding it. Put `workouts.json`
(preferred, since it includes ai_advise's TSS and zone labels) or `workoutDB.bin` in `%APPDATA%\Sporterlay`, or
point to it with *Local workout files → Choose workout library file…*. The file is re-read when it changes.

## Local workouts
Any Zwift-format `.zwo` file works (SteadyState, Warmup, Cooldown, Ramp, IntervalsT, FreeRide, MaxEffort).
Drop files into the user workouts folder (tray → *Workouts → Open workouts folder*, i.e.
`%APPDATA%\Sporterlay\workouts`) and they show up in the menu.
Good sources: intervals.icu, TrainerDay and whatsonzwift.com all export `.zwo`.

## Credits
Zwift Click protocol details come from community reverse-engineering:
[zwift-click-bridge](https://github.com/michalbychawski/zwift-click-bridge),
[zwift_click_handling](https://github.com/jat255/zwift_click_handling) and
[ajchellew/zwiftplay](https://github.com/ajchellew/zwiftplay).

## Settings & logs
`%APPDATA%\Sporterlay\settings.json` (FTP, weight, position, scale, smoothing, device IDs, …) and
`sporterlay.log` next to it. Set `fe_device_id` / `hr_device_id` to pin a specific trainer or strap
if a neighbour's device gets picked up (the IDs are in the log).

## Running on Linux (for development)
```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python -m sporterlay --demo --workout workouts/VO2max_5x3.zwo
```
For a real dongle, allow access to the stick:
```bash
echo 'SUBSYSTEM=="usb", ATTRS{idVendor}=="0fcf", MODE="0666"' | sudo tee /etc/udev/rules.d/99-ant-usb.rules
sudo udevadm control --reload && sudo udevadm trigger
```
On a Wayland desktop (e.g. GNOME) Sporterlay runs through XWayland by itself, so it can sit at the top and stay
on top and click-through (fullscreen video will still cover it). Set `QT_QPA_PLATFORM` yourself to override.
