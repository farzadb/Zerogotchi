# User guide

[Back to Zerogotchi](../README.md) · [Installation](installation.md)

[Auto WiFi Attack](#auto-wifi-attack) · [Manual WiFi Attack](#manual-wifi-attack) · [Saved captures](#saved-captures) ·
[Upload queue](#upload-queue) · [Diagnostics](#diagnostics) ·
[Sub-Ghz](#sub-ghz-monitor) · [Wardriving](#wardriving) · [Meshmapping](#meshmapping) · [Range Test](#range-test) · [Mesh Coverage](#mesh-coverage) · [Settings](#settings-and-dashboard) ·
[OnlineHashCrack](#onlinehashcrack) · [Private Zones](#private-zones) · [Survey uploads](#survey-uploads)

Use **F/X** or the arrow keys to move, **Enter** to select, and **Esc** to go
back or stop. Use Auto and Manual WiFi Attack only on networks and clients you own or are
authorized to test.

Press **P** on an active Auto or Wardriving dashboard to pause, then press
**P** again to resume. Auto saves any packets received before the pause and
retries the same target on resume if it still needs a usable result.
Wardriving finishes an in-progress scan and discards its results if paused.
**Esc** still ends the session while paused.

## Auto WiFi Attack

1. Select **Auto WiFi Attack → Start sweep** and confirm the scope.
2. With an OnlineHashCrack key configured, review the upload terms and consent.
3. Enter your Cardputer user password. The sweep runs unattended after this.

Auto takes one scan and visits eligible BSSIDs in signal order. Each target gets
up to 25 seconds or until a usable handshake or PMKID is found. The same USB
monitor interface stays up across targets. Auto listens passively on supported
DFS, no-IR, and 6 GHz channels. It gives an access point one short passive retry
if it returns no packets.

Auto skips hidden, open, enterprise, WPA3-only, and unsupported-channel
networks, along with blocked SSIDs and BSSIDs with an existing usable
handshake or PMKID. Other APs with the same SSID can still be eligible.

The dashboard reports the current radio phase, visited targets, usable results,
and completed deauth bursts across the session. It idles after the sweep.
Press **Esc** to return. During a sweep, **Esc** closes and saves the current
capture. **Auto WiFi Attack → Session log** shows decisions, capture outcomes, and
upload results. Each sweep replaces the previous log.

## Manual WiFi Attack

Select **Manual WiFi Attack**, accept the scope disclaimer, scan, and select a BSSID.

| Mode | Behavior |
| --- | --- |
| **Passive Capture** | Listens for WPA authentication frames and PMKIDs. |
| **Deauth Attack** | Discovers clients on the selected AP and sends directed bursts until you press **Esc**. |
| **Active Capture** | Captures while directing deauth bursts at observed clients on the selected AP. |

The themed Manual WiFi Attack dashboard shows the target, radio phase, elapsed time,
capture size, client counts, deauth results, and handshake or PMKID progress.
Capture modes stop on a usable result or **Esc**.
Clients using Protected Management Frames may ignore injected deauth frames.
Support for individual WPA/WPA2 security variants depends on the observed
exchange and `hcxpcapngtool`.

The app asks for your Cardputer user password in a masked field for privileged
radio access. The helper temporarily brings down idle managed interfaces on
the chosen USB radio and restores them after the session. Keep the onboard
adapter connected if you use it for SSH and uploads.

## Saved captures

Under **Manual WiFi Attack → Saved captures**, entries are listed by network name.
Zerogotchi keeps the PCAP and saves usable target-filtered hashes as
`.hc22000`. Earlier `.22000` files are also readable.

**Clear all handshakes** prompts before deleting local entries with usable
hashes and their corresponding PCAPs. PCAP-only entries and remote
OnlineHashCrack tasks stay available.

## Wardriving

1. Select **Wardriving → Start** and enter your Cardputer user password to
   power GPS. Grove GPS uses the normal gpio permissions and skips this password prompt.
2. Watch Wi-Fi detections from the latest scan, new Wi-Fi and Bluetooth LE
   addresses saved this session, satellites in view, and your latest latitude
   and longitude. Previously logged BSSIDs still count as seen. A stale position is labeled **Last GPS fix**.
3. Press **Esc** to stop. With a saved survey, the summary offers each upload
   service that has credentials configured, along with **Exit to main menu**.
   With both accounts configured, **Upload to All** appears first and submits to each service after confirmation. **Upload** is preselected on the confirmation screen.
   Find local reports later under **Wardriving → Saved surveys**.

Wardriving scans Wi-Fi through NetworkManager and Bluetooth LE through the
built-in Bluetooth controller concurrently. With a fresh GPS fix, it saves each new BSSID
or BLE address with measured signal strength and coordinates in a local WiGLE
CSV. The address index survives app restarts and also imports addresses from
existing local surveys. BLE devices that rotate addresses may appear more than
once. The Wi-Fi adapter defaults to the onboard `wlan0` and can be changed
in Settings.

## Meshmapping

1. Attach the **Cap LoRa-1262** with its antenna. Select **Meshmapping** below
   **Wardriving** on the main menu.
2. Under **Radio presets**, select the profile that matches your local network.
   The default USA profile listens at 910.525 MHz (SF7, BW62.5, CR5). EU/UK
   listens at 869.618 MHz (SF8, BW62.5, CR8).
3. Select **Start**. The receiver listens continuously and never transmits.
   The dashboard counts unique, signed MeshCore advertisements and displays
   the current GPS position, estimated accuracy, and satellites in view.
   A forwarded advertisement can identify a node beyond direct radio range.
4. Press **Esc** to stop. GPS-tagged sightings are saved in
   `~/.local/share/zerogotchi/mesh/`. If a WDG Wars key is configured and
   there are mappable nodes, choose **Upload to WDG Wars** and confirm. To
   retry an earlier upload, open **Meshmapping → Saved surveys**.

Uploads use advertised node coordinates when available. For a directly
received advertisement without coordinates, the receiver's GPS fix marks
the reception location. Forwarded advertisements without node coordinates
stay in the local survey. Private Zones pause listening and are checked
again before upload.

## Range Test

Passive Meshtastic coverage and range testing. A fixed Meshtastic node running
the Range Test module sends sequential `seq N` packets; carry the Zero away from
it and watch where reception degrades. The receiver only listens and never
transmits.

1. Attach the **Cap LoRa-1262** with its antenna. Select **Meshtastic Range Test**
   below **Meshmapping** on the main menu.
2. Match the sender's radio exactly. Set **Spreading factor**, **Bandwidth**, and
   **Coding rate** to the sender's values, and **Frequency** to the exact channel
   frequency shown in the Meshtastic app under **Radio Configuration → LoRa**. A
   receiver on the wrong radio values or frequency hears nothing. For example, YYC
   Mesh uses SF11, 500 kHz, CR 4/8 at 902.6875 MHz. (Stock public meshes run
   SF11, 250 kHz, CR 4/5 — "Long Fast".)
3. To read sequence numbers, set **Channel** and **Channel key** to the channel
   the sender transmits on. The defaults (`LongFast` and `AQ==`) decode the
   public default channel. For a private channel, enter its name and paste its
   base64 key from the Meshtastic app. The over-the-air header is never
   encrypted, so the sending node and signal are logged even without the key —
   only the sequence number needs it.
4. Select **Start**. With a Cap/HAT GPS (the default source) you are asked for
   your Cardputer login password once, to power the GPS rail — the same prompt
   Wardriving uses; a Grove GPS needs no password. The dashboard then counts
   received packets, unique senders, and range-test packets, and shows the
   current GPS position. Give the receiver a clear view of the sky and a minute
   to get a fix. Press **Esc** to stop.

Every received packet is saved with its time, sending node, RSSI, SNR, hop
counts, decoded payload, and the GPS position where it arrived, under
`~/.local/share/zerogotchi/rangetest/` as a JSON survey and a matching
`.csv` for mapping tools. The stop screen summarises, per sender, how many
packets arrived, the delivery rate and packets lost (from gaps in the sequence),
and the best and average SNR. Reopen a survey under **Range Test → Saved
surveys**. Private Zones pause logging, so observations inside a zone are never
recorded.

## Mesh Coverage

Where Range Test measures one link, Mesh Coverage measures the whole mesh: how
many nodes you can hear from each spot, and which of them are in direct radio
range versus only reachable through relays. It listens on the mesh's radio and
reads the cleartext header of every frame, so it needs no channel key and
counts traffic on any channel. Nodes on the public default channel (PSK `AQ==`)
are additionally labelled with the name they broadcast about themselves; nodes
on channels whose keys you do not have are logged by number. Drive or walk the
area and it logs where each node was heard; the receiver only listens and never
transmits.

1. Attach the **Cap LoRa-1262** with its antenna. Select **Mesh Coverage** below
   **Meshtastic Range Test** on the main menu.
2. Set **Spreading factor**, **Bandwidth**, **Coding rate**, and **Frequency** to
   match the local mesh. These are the same radio settings as Range Test — change
   them in either place and both modes follow. There is no channel or key to set;
   names resolve on the default channel automatically, whatever radio preset it uses.
3. Select **Start**. As with Range Test you are asked once for your Cardputer
   login password to power the GPS (a Grove GPS needs none). The dashboard shows
   the total nodes heard and how many were heard directly, plus the current GPS
   position. Move around to extend coverage; press **Esc** to stop.

A node heard with no hops consumed is in direct RF range; a node heard only
after one or more relays is reachable through the mesh but not directly. Every
packet is saved with its time, node (and its name, when known), hop count, RSSI,
SNR, and the GPS position where it arrived, under
`~/.local/share/zerogotchi/coverage/` as a JSON survey and a matching `.csv`
(with `name`/`short`, a `direct` column, and per-packet coordinates) for mapping
tools. A node first heard before it broadcast its name is back-filled once the
name arrives, so every sighting of it carries the label.

Each packet also keeps its packet id (`id`) and the header's relay byte
(`relay`): the last byte of the id of the node whose transmission was heard,
so a relayed packet shows which nearby node passed it on. The CSV writes it as
two hex digits (`f3`) and leaves it blank when the transmitting node runs
firmware older than Meshtastic 2.6, which doesn't fill it in (0 in the JSON).
One byte can match more than one node, so compare it with the nodes you know.

Mesh Coverage also records your own path: at a set interval, whether or not a
packet arrives, it logs the GPS position as a track and saves it beside the
survey as a `.gpx` file with the same name. Open it in any mapping tool (Google
Earth, OsmAnd, gpx.studio, QGIS) to see the whole walk or drive, including the
stretches where nothing was heard; a survey is saved even if no packets were
heard at all. Choose the interval under **Mesh Coverage → GPS track**: 1, 2, 5,
10, 15, 30, or 60 seconds (default 5). A shorter interval gives a finer track
when driving; a track holds up to 20,000 points (about 28 hours at 5 seconds,
5½ hours at 1 second). The track starts a new segment after a GPS dropout of
more than 30 seconds (or three intervals, if longer), so maps do not draw a
straight line across the gap.

The stop screen summarises distinct nodes, how many were direct, the closest
direct node, the deepest relayed node (named where known), and the number of
GPS track points. Reopen a survey under **Mesh Coverage → Saved surveys**.
Private Zones pause logging: no packets or track points are recorded inside a
zone, and the track resumes as a new segment on leaving it.

## Sub-Ghz Monitor

1. Complete the **Kernel SPI setup** below for your hat, then open
   **Sub-Ghz → Hat** and choose the attached CC1101 board.
   For the switch-selected Kasiin RF 2in1, select **Kasiin RF 2in1 v1** and
   move its physical switch to **CC1101**.
2. Choose **Frequency**. Presets are 310, 315, 330, 390, 418, 430, 430.5, 433.92, 868, and 915 MHz. **Custom**
   accepts 300–348, 387–464, or 779–928 MHz. Use an antenna suited to the band.
3. Set the **Threshold**, then select **Monitor**. The screen plots recent RSSI
   and shows current signal strength, peak level, elapsed time, and threshold
   events. **Resync** counts automatic receiver recoveries. Brief state changes
   are rechecked and recovered automatically. Repeated failures show a hat
   connection/profile error. An event begins when RSSI crosses the threshold. A 3 dB hysteresis
   reduces repeated counts near that threshold.
4. Press **P** to pause/resume or **Esc** to stop. Display sleep follows DarkTime.

This mode receives continuously on one selected frequency with approximately
271 kHz filter bandwidth. RSSI is an estimated signal level. Events represent
energy above the threshold. The RSSI graph does not decode protocols.

### Record, save, and replay

From Monitor press **R Record**. The app switches to raw **ASK/OOK** pulse
recording at the selected frequency. Send the signal from your test remote,
then press **R Stop recording** or **Esc**. Recording stops automatically after
15 seconds. The RSSI threshold controls when recording starts; lower it if a
weak signal does not trigger capture. An empty recording is reported clearly.

**Replay** is selected by default. Choose **Replay**, **Save**, or **Erase**. Erase discards an unsaved recording;
Save keeps its frequency and signed pulse durations in a private JSON file
under `~/.local/share/zerogotchi/subghz/`. Open **Sub-Ghz → Saved** (directly
below Monitor) to replay or erase a saved transmission. Replay asks for
confirmation with **Replay Once** selected by default. **Replay Until Cancel**
repeats at the saved frequency with a one-second gap between transmissions.
**Esc** stops transmission or cancels the gap immediately. It uses a low-power PA setting.

This is raw OOK capture, not a universal RF recorder: FSK/GFSK, encrypted and
rolling-code systems are not reproduced by this mode. Replay timing is
quantized to approximately 50 microseconds through the CC1101 hardware FIFO.
Lost GPIO edges, too much noise, and FIFO underruns produce errors rather than
silently claiming a successful recording/replay. Antenna and hat matching can
limit performance at frequencies outside their intended band. Transmit only
on frequencies permitted in your location and with authorized equipment.
For a Flipper test, use **Read RAW**, the same frequency, and **AM650**;
ordinary Read may not recognize an unknown OOK signal.

### Optional Library

Open **Sub-Ghz → Library**, directly below Saved. The app asks whether to
**Import from GitHub**, **Browse Library**, or **Not now**. Nothing downloads
until you select Import. The source is
[Zero-Sploit/FlipperZero-Subghz-DB](https://github.com/Zero-Sploit/FlipperZero-Subghz-DB/tree/main/subghz).
No third-party signal files are bundled with the app or stored in this GitHub
repository. Upstream does not specify a license; its files remain separate
from Zerogotchi's MIT-licensed code and artwork.

The download can exceed 170 MB. The app requires 768 MB of free space and caps
the compressed archive at 256 MB. It displays a percentage when GitHub supplies
a download size; otherwise the moving progress bar shows bytes received.
The import stage shows progress and imported/skipped counts. **Esc** cancels,
removes the temporary download, and keeps already completed imports. Retrying
skips existing files and never overwrites your SSH-added or edited recordings.

Only Flipper **RAW version 1**, **OOK270/OOK650**, supported CC1101 frequencies,
and recordings within the existing 15-second/100,000-pulse limits are imported.
Key/protocol files, BinRAW, FSK/custom presets, oversized or malformed files,
jamming, access-code brute-force collections, and specified safety-related
categories are skipped. The final summary separates imported, existing,
unsupported, and excluded files. Importing never starts the radio or replays a
signal. Playback still requires selecting a file and confirming **Replay Once** or choosing **Replay Until Cancel**.

**Browse Library** preserves upstream folders and paginates large directories.
Select a file to replay or erase it. Personal `.sub` files can also be placed
here or in the ordinary Saved recordings directory. Unsupported files show an
explanation when opened. Replay retains the approximately 50-microsecond timing
resolution described above.

To manage the Library over SSH (replace the host/user if needed):

```sh
ssh unagi@zero2.local 'mkdir -p ~/.local/share/zerogotchi/subghz/library/My_Remotes'
scp My_Remote.sub unagi@zero2.local:.local/share/zerogotchi/subghz/library/My_Remotes/
ssh unagi@zero2.local 'rm ~/.local/share/zerogotchi/subghz/library/My_Remotes/My_Remote.sub'
```

Reopen the folder in the app to refresh its listing. Imported files live under
`~/.local/share/zerogotchi/subghz/library/Zero-Sploit/`. If `XDG_DATA_HOME` is
configured, the Library follows that location instead. Changes to the source
collection, compatibility filters, or file formats can change import totals.

### CC1101 hat profiles

These are **Cardputer Zero GPIO numbers**, translated through the EXT header.
The host uses SPI0 SCLK=11, MOSI=10, and MISO=9.

| Profile | CC1101 CS | Other controls | Verification |
| --- | --- | --- | --- |
| Kasiin RF 2in1 v1 | GPIO22, kernel CS1 | GDO0=23; physical CC1101/NRF24 switch | Tested on zero2 with CC1101 version 0x14 |
| Kasiin RF 2in1 v2 | GPIO15, kernel CS1 | GDO0=7; NRF24 CS=22 held high and CE=23 held low | Documented pinout, hardware test pending |
| Pingequa CC1101 + NRF24 | GPIO14, kernel CS1 | GDO0=7; NRF24 CS=22 held high and CE=23 held low | Monitor verified by issue #4 reporter on a DIY build; local hardware test pending |
| M5Stack Cap CC1101 | Kernel CS1, GPIO7 | GDO0=15, RF switch=14, power=26; GDO2 selects the RF path | Documented pinout, hardware test pending |

### Kernel SPI setup

The LCD and the hat share SPI0. Each hat needs its CC1101 chip select managed
by the kernel so display transfers cannot overlap a selected radio.
The stock Cap CC1101 already matches the default GPIO7 chip select.
For another profile, back up `/boot/firmware/config.txt`, then add the
appropriate line **after the Cardputer Zero overlay**, under `[all]`.

| Hat | Overlay line |
| --- | --- |
| Kasiin RF 2in1 v1 | `dtoverlay=spi0-2cs,cs0_pin=8,cs1_pin=22` |
| Kasiin RF 2in1 v2 | `dtoverlay=spi0-2cs,cs0_pin=8,cs1_pin=15` |
| Pingequa CC1101 + NRF24 | `dtoverlay=spi0-2cs,cs0_pin=8,cs1_pin=14` |
| M5Stack Cap CC1101 | `dtoverlay=spi0-2cs,cs0_pin=8,cs1_pin=7` |

Use one matching line and restart the device. GPIO8 remains the LCD select.
When changing between hats with different chip selects, update this line
and restart again. Monitor checks the active configuration before starting.
Keep your original boot file as a backup. Returning to a standard SPI LoRa cap
also requires restoring the default GPIO7 chip select and restarting.

The app verifies the chip identity, tuned frequency, and receive state.
It restores the hat control pin configuration on exit and keeps the shared
cap/LCD power enabled, following the stock cap app's power handling.
Close another app using the same SPI radio before starting Monitor.

Pinout sources are the manufacturer's RF 2in1 guides, M5Stack's Cap CC1101
and Cardputer Zero documentation, and the Pingequa design reference.

- [Kasiin RF 2in1 v1](https://kasiin.com/blog/2025-11-26-cardputer-adv_rf_2in1-module/)
- [Kasiin RF 2in1 v2](https://kasiin.com/blog/2026-01-22-cardputer-adv_rf_2in1-20-module/)
- [M5Stack Cap CC1101](https://docs.m5stack.com/en/arduino/projects/cap/cap_cc1101)
- [Cardputer Zero EXT header](https://docs.m5stack.com/en/CardputerZero)
- [Pingequa pin mapping](https://github.com/pingequalab/cardputer-adv-cc1101-nrf24-auto-switch/blob/main/docs/pin-mapping.md)

## Lifetime Results

Open **Results** from the main menu. Auto and Manual show sessions, completed
capture attempts, WPA handshakes, PMKID-only results, and the percentage of
attempts that saved either usable result. Manual also shows deauth-only
sessions. Canceled attempts count if they saved usable material. Wardriving
shows sessions, completed Wi-Fi scans, and new Wi-Fi and BLE addresses saved.
**Meshtastic Range Test** shows sessions, total packets heard, range-test
packets decoded, and how many packets were tagged with a GPS position. **Mesh
Coverage** shows sessions, packets heard, node sightings, how many were heard
in direct RF range, and GPS-tagged packets.

Counters start with this version. **Reset lifetime results** clears the
counters for every mode. Saved captures, surveys, and the Wardriving
address index are retained.

## Grove GPS Unit v1.1

Zerogotchi supports the **M5Stack GPS/BDS Unit v1.1**, SKU **U032-V11**,
using the stock Cardputer Zero HY2.0-4P Grove port. Select
**Settings → GPS Source → Grove GPS v1.1 (U032-V11)**. The existing
**GNSS HAT / Cap** profile remains the default after an upgrade.

Connect it using the standard four-wire Grove cable:

| Wire | Unit GPS v1.1 | Cardputer Zero host |
| --- | --- | --- |
| Black | GND | GND |
| Red | 5 V power | Grove 5 V output |
| Yellow | Unit UART RX | Host UART TX, GPIO14 |
| White | Unit UART TX | Host UART RX, GPIO15 |

The module uses **115200 baud, 8N1**, **3.3 V UART logic**, and **5 V power**.
The stock UART is `/dev/serial0`; the app receives NMEA and does not send
module configuration or firmware commands. Grove UART selection is
`grove_fun=0`, and its power is enabled through `grove_5v_out`. The driver can
report an enabled control as `255`; the app accepts both `1` and `255` as on.

Choose **Check GPS** to temporarily enable the selected receiver and check
for NMEA, satellites in view, and a current position. The check lasts about
six seconds; **Esc** cancels it. No fix during that check is normal for a cold
receiver or indoors. Give the antenna a clear view of the sky and use a longer
Wardriving session to acquire a fix. A lit satellite icon means valid NMEA,
not necessarily a usable position. Diagnostics also shows the selected source
and explains inactive Grove power or unavailable UART access.

The Grove source uses the stock user's `gpio` and `dialout` access without a
sudo prompt. Its original Grove power/mux and UART settings are restored when
leaving the session, including setup failure and Check GPS cancellation. It
does not change the Cap's external power rail. Auto still asks for the user
password for its existing Wi-Fi radio operations.

**The Grove and EXT GPS connections share GPIO14/15 and the same UART.**
Use one GPS transmitter at a time. Do not connect the Grove GPS while an attached
HAT/Cap is also driving that UART. The app cannot electrically isolate competing
senders. In particular, keep the Cap GPS profile when using the stock LoRa Cap's
built-in GNSS. The Grove port is reserved for UART while this profile is active,
so a Grove I²C peripheral cannot use that connector concurrently. An active
serial console is left untouched and reported as unavailable.

Validation covers the actual Cardputer Zero Grove controls and UART settings,
plus checksum-validated simulated NMEA fixes/satellites through a pseudoterminal.
The U032-V11 module itself was not available for an end-to-end hardware/fix test.

Pinout and default UART references:
[M5Stack Unit GPS v1.1](https://docs.m5stack.com/en/unit/Unit_GPS_v1.1),
[Cardputer Zero Grove routing](https://docs.m5stack.com/en/CardputerZero#hy2.0-4p).

## Text input

Use the built-in **Sym** layer to enter the blue printed symbols, including
`_ - < > +`, punctuation, quotes, and backslashes. Zerogotchi reads the stock
Cardputer Zero symbol keycodes directly; no system keymap or firmware change
is needed. Shift continues to capitalize letters. Field-specific validation
still applies when saving (for example, a numeric field does not accept text).

## Settings and dashboard

| Setting | Purpose |
| --- | --- |
| **Theme** | Choose the default Acidburn portraits, the animated Computer face, or Zero Cool. The setting applies to Auto and Wardriving. |
| **WiFi Adapter** | Set the radio for Auto and Manual WiFi Attack. |
| **Wardriving Adapter** | Choose the Wardriving interface independently. |
| **GPS Source** | Choose GNSS HAT/Cap (default) or Grove GPS v1.1 (U032-V11), then Check GPS to test NMEA input, satellites, and fix status. |
| **SSID allow list** | Enter case-sensitive, comma-separated SSIDs for Auto WiFi Attack and Wardriving. Quote names containing commas. Leave empty to discover all Wi-Fi names. The block list takes precedence. The Wi-Fi radio may still hear other broadcasts. Bluetooth LE observations use addresses and have no SSID. |
| **SSID block list** | Enter case-sensitive, comma-separated SSIDs. Quote a name that contains commas. With a block list enabled, hidden SSIDs are excluded when their names cannot be checked. |
| **Private Zones** | Add GPS circles where survey recording pauses. |
| **OnlineHashCrack API key** | Save a masked key for WPA hash submissions. |
| **WiGLE** | Save and test the WiGLE API name and token, and manage survey uploads. |
| **WDG Wars** | Save and test the WDG Wars API key, and manage survey uploads. |

The satellite indicator lights after valid GNSS data arrives, the globe reflects
NetworkManager's internet check, and the battery fill uses the stock gauge.
The satellite indicator can light before a fix is available. When the app
powers the stock external 5 V rail for the HAT, it restores the rail when you
leave the mode. The Grove profile instead uses the Grove power and UART selector,
restoring their original states when the GPS session ends.

## OnlineHashCrack

After setting a key, choose **Submit WPA hashes** in a saved capture or
respond to the prompt when Manual WiFi Attack saves a usable result. Accept the
[service terms](https://www.onlinehashcrack.com/terms-conditions.php) before
sending. With upfront consent, Auto submits new results during its sweep
and retries temporary connection failures while idling.

The app sends mode 22000 hashes in batches of up to 50 and shows accepted,
skipped, and rejected totals. PCAPs stay on the Cardputer.

## Private Zones

1. Open **Settings → Private Zones → Add zone**.
2. Enter the circle center as latitude and longitude in decimal degrees,
   followed by the radius in meters. For example, `40.0,-74.0,150` creates a
   150-meter circle. Use negative values for south and west.
3. Press **Enter** to save. Select a saved circle to edit or remove it.

With a zone configured, Wardriving waits for a fresh GPS fix before scanning.
It displays **Private** and pauses scans when a circle overlaps the estimated
GPS accuracy area. It resumes after a fresh fix places you outside the zones.
Auto applies the circles to its location-tagged survey snapshots.

Both upload services recheck the current zones and the existing SSID block list
before sending a saved survey. This filters matching rows out of the upload
copy while keeping the original local CSV. GPS and radio measurements are
estimates. Allow extra radius at the edge of an area you want to protect.

## Survey uploads

In **Settings → WiGLE → Set API credentials**, enter the **API Name** from
your [WiGLE account page](https://wigle.net/account) and press **Enter Next**.
Then enter the **API Token** and press **Enter Save**. Both values are
case-sensitive. Use the API credentials shown on that account page instead
of your website login. The app confirms that the pair was saved and checks
account access automatically. If offline, connect to the internet and choose
**Test credentials** later. Esc on the token screen returns to the name step.
Saved credentials remain available when reopening the app. With credentials configured, Auto can
save one local survey after a fresh GPS fix. Wardriving saves local observations
regardless of whether credentials are configured.

In **Settings → WDG Wars**, choose **Set API key** and enter the 64-character key
from your WDG Wars account. **Test API key** verifies access through the profile
endpoint. The app stores the key in an owner-only settings file.

Choose a destination when Wardriving ends or select a file under **Saved surveys**.
Confirm to send the filtered Wi-Fi and BLE addresses, names, signal levels,
and GPS coordinates.
WDG Wars uses its signed telemetry API for Wi-Fi and BLE. The upload screen
shows separate results when sending to both services. Survey accuracy is estimated from the
receiver’s HDOP. WPA hash submissions use the separate OnlineHashCrack flow.

## Upload queue

After confirming an upload, Zerogotchi saves a private snapshot in the queue.
WiGLE and WDG Wars have separate jobs even when you choose **Upload to All**.
MeshCore exports and consented OnlineHashCrack submissions use the same queue.
Auto queues hashes only after its existing upfront upload consent.

Pending jobs survive app exit and restart. Version 0.4.27 fixes worker lookup
when launching through the stock launcher or `/usr/bin/zerogotchi`; existing
pending jobs resume without recreating the queue. While Zerogotchi is open, they retry
when internet access returns, including while a session is running or the
display is asleep. Temporary connection and server failures use increasing
retry delays. Authentication, privacy, and invalid-data failures need attention.

Open **Upload queue** from the main menu, then select **Refresh** to see the
latest states and results. Select a pending or failed entry to retry or cancel.
Re-sending the same snapshot to the same destination reuses its queue entry.
An interrupted request may have reached the provider before the app stopped.
A retry can therefore return a duplicate or merge result.

Current private zones and the Wi-Fi SSID block list are checked again before
survey upload. Credentials are read from Settings at send time. Saved payloads
and queue history are stored under
`~/.local/share/zerogotchi/upload-queue/`.

## Diagnostics

Select **Diagnostics** from the main menu to check configured Wi-Fi interfaces
and monitor support, Bluetooth power, internet access, GNSS input and satellites,
LoRa SPI availability, backlight control, free storage, tools, list settings,
and saved-credential status. Select a row for its full details or **Refresh checks**
to run again. This screen reports interface availability. A live GPS fix and
the Meshmapping screen provide the receiver checks during normal operation.
The existing provider settings offer account verification.

## Display sleep

Zerogotchi follows **APPLaunch → Settings → Screen → DarkTime**, including
**Never**. Collection and upload retries continue while the backlight is off.
The first keypress wakes the display. Subsequent keys operate the app normally.
Brightness is restored when the app exits.

## Local files

| Data | Default location |
| --- | --- |
| Lifetime results and Wardriving address index | `~/.local/share/zerogotchi/results.sqlite3` |
| Captures and hashes | `~/.local/share/zerogotchi/captures/` |
| WiGLE surveys | `~/.local/share/zerogotchi/wigle/` |
| Mesh surveys | `~/.local/share/zerogotchi/mesh/` |
| Range-test surveys (JSON and CSV) | `~/.local/share/zerogotchi/rangetest/` |
| Coverage surveys (JSON and CSV) and GPS tracks (GPX) | `~/.local/share/zerogotchi/coverage/` |
| Latest Auto session log | `~/.local/share/zerogotchi/auto-session.log` |
| Settings and owner-only credentials | `~/.config/zerogotchi/` |

The app honors `XDG_DATA_HOME` and `XDG_CONFIG_HOME` when set.
