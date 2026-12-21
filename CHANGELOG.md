# Changelog

This file tracks user-visible changes to Zerogotchi's GitHub releases.
For setup and controls, see the [user guide](docs/guide.md) and
[installation instructions](docs/installation.md).

When adding a user-facing feature, update the README and the relevant guide,
then record the change under **Unreleased**. Move those entries under the
version heading when publishing a release.

## Unreleased

- Add receive-only **Mesh Coverage** for the Cap LoRa-1262: a passive survey of
  how much of a Meshtastic mesh you can hear from each spot. It reads every
  frame's cleartext header, so it needs no channel key and counts traffic on any
  channel, and classifies each node as heard directly (0 hops, true RF range) or
  only via relays. Logs each sighting with hop count, RSSI, SNR, and GPS, shows a
  live node and direct-node count, saves JSON and CSV coverage surveys under
  `coverage/`, and folds session totals into Lifetime Results. Shares the mesh
  radio settings with Range Test. Nodes on the public default channel (PSK
  `AQ==`) are labelled with the name they broadcast about themselves -- read from
  their NodeInfo and verified against the sender, with earlier sightings
  back-filled once the name is heard; nodes on other channels stay by number.
  Verified on-device against a live Meshtastic mesh. Also records a GPS track
  at an interval set under **Mesh Coverage → GPS track** (1 to 60 seconds,
  default 5), whether or not packets arrive, saved beside each survey as a
  `.gpx` file for mapping the whole walk or drive; GPS dropouts and Private Zones
  split the track into segments, and a survey is kept even if nothing was heard.
  The track was tested offline only. Each packet also records its packet id and
  the header's relay byte (the last byte of the id of the node that transmitted
  the copy heard; Meshtastic 2.6 and later), saved as `id` and `relay` columns,
  so relayed traffic shows which nearby node passed it on. Tested offline only.

- Add receive-only **Meshtastic Range Test** for the Cap LoRa-1262: a passive
  coverage and range-testing mode alongside Meshmapping. Set the sender's exact
  LoRa radio (spreading factor, bandwidth, coding rate), frequency, and channel
  (public default or a private base64 key), then it logs each received packet
  with RSSI, SNR, hop counts, and GPS position, and decodes Range Test `seq`
  numbers to report per-sender delivery rate and loss. Prompts once for the
  login password to power the GPS receiver, like Wardriving. Saves GPS-tagged
  JSON and CSV surveys under `rangetest/`, reports a summary on stop, and folds
  session totals into Lifetime Results. Also surfaces packet SNR from the LoRa
  cap, previously discarded. Verified on-device against a live Meshtastic sender
  on a private channel.

## [0.4.28](https://github.com/unagisan69/Zerogotchi/releases/tag/v0.4.28)

- Correct the Pingequa CC1101 + NRF24 profile to GPIO14 chip select and document its matching kernel SPI overlay separately from Kasiin v2. Both the app profile and boot configuration must match; reboot after changing the overlay. Fixes issue #4, with successful Monitor detection reported on the reporter's DIY hardware. Offline regression checks only locally; the device was unavailable.

## [0.4.27](https://github.com/unagisan69/Zerogotchi/releases/tag/v0.4.27)

- Fix background uploads stuck pending when launched through the stock launcher or `/usr/bin/zerogotchi`: resolve the application symlink before locating the upload worker. Existing queued jobs and payloads remain intact.
- Fix the startup update check using the same resolved helper path. Add subprocess regression coverage for both packaged symlinks, startup update discovery, and an isolated pending-to-sent queue job.

## [0.4.26](https://github.com/unagisan69/Zerogotchi/releases/tag/v0.4.26)

- Add Settings → GPS Source for the existing GNSS HAT/Cap and M5Stack GPS/BDS Unit v1.1 (U032-V11) on Grove. Configure 115200 8N1, UART routing, and Grove 5V power; restore original Grove controls and serial settings on exit.
- Add a bounded Check GPS option, source-aware diagnostics, UART session locking, and Grove setup/rollback tests. Grove GPS uses stock gpio/dialout permissions without new privileged services or system configuration changes.
- Verified Grove control switching and serial fixtures on a Cardputer Zero. The U032-V11 itself was not available for a physical reception/fix test.

## [0.4.25](https://github.com/unagisan69/Zerogotchi/releases/tag/v0.4.25)

- Fix the built-in Cardputer Zero Sym key mapping in all text fields, including `_`, `-`, `<`, `>`, `+`, and the remaining stock symbols. Keep letter Shift handling and field validation unchanged.
- Add editor tests for all 32 dedicated Sym keycodes, Shift independence, input limits, deletion, and saving validated text.

## [0.4.24](https://github.com/unagisan69/Zerogotchi/releases/tag/v0.4.24)

- Default recording/Library actions to Replay, and default replay confirmation to Replay Once.
- Add Replay Until Cancel with Esc cancellation and an interruptible one-second gap between transmissions.

## [0.4.23](https://github.com/unagisan69/Zerogotchi/releases/tag/v0.4.23)

- Add Sub-Ghz Library with an explicit optional GitHub import, download/import progress, cancellation, compatibility/exclusion summaries, and a paginated SSH-manageable browser. No third-party waveforms are bundled.
- Read Flipper RAW OOK270/OOK650 `.sub` files from Saved and Library, using existing bounded replay.

## [0.4.22](https://github.com/unagisan69/Zerogotchi/releases/tag/v0.4.22)

- Add 310, 330, 390, 418, 430, and 430.5 MHz presets.
- Add raw OOK recording with R Record/Stop, Erase/Replay/Save actions, and Sub-Ghz Saved transmissions. Replay uses a bounded hardware FIFO stream, with explicit confirmation and Esc cancellation.
- Require kernel-managed chip select for CC1101 hats so LCD traffic cannot enter a radio transaction. Document the per-hat boot configuration.
- Stabilize CC1101 status reads using the silicon-errata workaround and wait for RX transitions.
- Recover transient RX exits by flushing and retuning the receiver. Show resynchronizations on Monitor and stop with an actionable error if recovery repeatedly fails.

## [0.4.21](https://github.com/unagisan69/Zerogotchi/releases/tag/v0.4.21)

- Added **Sub-Ghz → Monitor** with live CC1101 RSSI history, peak signal level, threshold events, pause/resume, and frequency presets/custom tuning.
- Added documented profiles for Kasiin RF 2in1 v1/v2, Pingequa dual-radio boards, and M5Stack Cap CC1101. RF 2in1 v1 was hardware-tested on zero2.

## [0.4.20](https://github.com/unagisan69/Zerogotchi/releases/tag/v0.4.20)

- Added Diagnostics for radio interfaces, GPS, connectivity, storage, tools, and configuration.
- Fixed internet detection to read NetworkManager connectivity without requiring privileged rechecks.
- Follow APPLaunch DarkTime, including Never. The first keypress wakes the display while collection continues.
- Added a persistent Upload queue for WiGLE, WDG Wars, MeshCore, and consented OnlineHashCrack submissions. Pending jobs retry while the app is open and online, with separate provider outcomes and manual retry/cancel controls.

## [0.4.19](https://github.com/unagisan69/Zerogotchi/releases/tag/v0.4.19)

- Clarified WiGLE credential setup with numbered steps, a Next action, a visible API Name, saved status, and automatic account verification.
- Added a quiet background update check on launch, with Update selected by default.
- Updates show download and installation progress and restart the app after installation, following meshcore-zero's update flow.

## [0.4.18](https://github.com/unagisan69/Zerogotchi/releases/tag/v0.4.18)

- Use the canonical 16-character MeshCore ID for WDG Wars and show merge and rejection details.
- Open saved Meshmapping surveys to retry a WDG Wars export.

## [0.4.17](https://github.com/unagisan69/Zerogotchi/releases/tag/v0.4.17)

- Added receive-only **Meshmapping** for the Cap LoRa-1262, with unique MeshCore nodes, GPS status, local surveys, and optional WDG Wars export.

## [0.4.16](https://github.com/unagisan69/Zerogotchi/releases/tag/v0.4.16)

- Put **Upload to All** first in Wardriving export menus and preselect **Upload** on the confirmation screen.

## [0.4.15](https://github.com/unagisan69/Zerogotchi/releases/tag/v0.4.15)

- Scan Wi-Fi and Bluetooth LE concurrently and show Wi-Fi detections separately from newly logged addresses.
- Use WDG Wars’ signed upload API for Wi-Fi and BLE and show any rows without an import result.
- Offer **Upload to both** when WiGLE and WDG Wars credentials are saved, with an outcome for each service.

## [0.4.14](https://github.com/unagisan69/Zerogotchi/releases/tag/v0.4.14)

- Added an SSID allow list for Auto WiFi Attack and Wardriving.
- Added lifetime results and a counter reset for Auto, Manual, and Wardriving.
- Wardriving shows satellites in view, logs Bluetooth LE observations, and skips previously logged Wi-Fi and BLE addresses across sessions.

## [0.4.13](https://github.com/unagisan69/Zerogotchi/releases/tag/v0.4.13)

- Renamed the two attack modes to **Auto WiFi Attack** and **Manual WiFi Attack**.
- Renamed the setting to **SSID block list**. Existing entries carry over.

## [0.4.12](https://github.com/unagisan69/Zerogotchi/releases/tag/v0.4.12)

- Added **P** to pause or resume Auto and Wardriving. **Esc** ends either session.
- Auto saves the current packets when paused and returns to the same access point if it still needs a usable result. Wardriving starts a fresh scan on resume.

## [0.4.11](https://github.com/unagisan69/Zerogotchi/releases/tag/v0.4.11)

- Added WDG Wars API key setup and a read-only account check. Wardriving offers configured destinations for WiGLE and WDG Wars uploads.
- Added **Private Zones** to pause Wardriving scans inside configured GPS circles or while waiting for a fresh fix. Both upload services apply the current zones and SSID block list to saved surveys before sending.

## [0.4.10](https://github.com/unagisan69/Zerogotchi/releases/tag/v0.4.10)

- Added MIT licensing for the app and artwork, Cardputer Zero AppStore listing metadata, and a real-device review demo.

## [0.4.9](https://github.com/unagisan69/Zerogotchi/releases/tag/v0.4.9)

- Added CardputerZero AppBuilder packaging for the Python framebuffer app. The AppBuilder and local builds share package metadata, assets, and the stock launcher entry.

## [0.4.8](https://github.com/unagisan69/Zerogotchi/releases/tag/v0.4.8)

- Added a WiGLE upload prompt at the end of Wardriving when a survey and credentials are available.
- Put Active Capture first and added a themed dashboard showing live attack and capture activity.
- Added an in-app GitHub release updater. Updated About with current features and author credit.

## [0.4.7](https://github.com/unagisan69/Zerogotchi/releases/tag/v0.4.7)

- First packaged GitHub release. Includes Auto and targeted attack modes, GPS-tagged Wardriving with WiGLE CSV export, and the Acidburn, Computer, and Zero Cool themes.
- Wardriving uses a separate adapter setting that defaults to the onboard Wi-Fi radio. Dashboard GPS, internet, and battery icons share a common height.
