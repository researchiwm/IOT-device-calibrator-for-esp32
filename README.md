# Smart Scale Configuration Editor

A PyQt5 desktop app for configuring the **IWM Smart Scale** (Innovative Waste Management Research Laboratory, Dalhousie University, Faculty of Agriculture). It connects to the scale's transceiver over USB serial and lets you:

- set the scale's Wi-Fi settings (home or enterprise networks like eduroam)
- set the scale ID and user email
- update the calibration factor
- set the scale's time zone
- watch the scale's live serial output

---

## Requirements

- Python 3.7+
- [PyQt5](https://pypi.org/project/PyQt5/)
- [pyserial](https://pypi.org/project/pyserial/)
- [pytz](https://pypi.org/project/pytz/)
- [tzlocal](https://pypi.org/project/tzlocal/)

```bash
pip install PyQt5 pyserial pytz tzlocal
```

The UI uses *Segoe UI* and *Consolas*, so it looks as intended on Windows. Other platforms use fallback fonts. Text is sized large (24 px), so the window works best on a large or high-resolution screen.

---

## Running

```bash
python scale_config_tool.py
```

Run it from the script's folder. Settings are saved to `scale_config.json` in the **current working directory**, so starting the app from a different folder starts with blank settings.

A splash screen shows for about 3 seconds, then the main window opens and starts looking for the transceiver.

---

## Connecting to the transceiver

The app finds the transceiver automatically:

1. It lists all serial ports, skipping Bluetooth, modem and virtual ports.
2. For each port, it opens the port at **115200 baud**, sends `Welcome to IWM`, and waits about 1.5 seconds for a reply.
3. The first port that replies with `Welcome to IWM` is used as the transceiver.

While nothing is connected, it rescans every 2 seconds. Once connected, the status shows `✅ Transceiver Found: <port>` and scanning stops.

If the transceiver is unplugged or stops responding, the status changes to `❌ Transceiver disconnected.` and scanning resumes after 5 seconds.

**🔁 Refresh Port** closes the current connection and scans again.

---

## Using the app

### Wi-Fi and scale settings

| Field | What to enter |
|---|---|
| Enterprise Wifi (yes/no) | `yes` for WPA2-Enterprise networks such as eduroam; `no` for a regular home or office network |
| Wi-fi Name | Network name (SSID) — **required** |
| Wi-Fi Password | Network password — **required** |
| Anonymous Identity | Enterprise networks only |
| EAP Identity | Enterprise networks only |
| Username | Enterprise networks only |
| Unique Scale ID | The scale's ID — **required** |
| User Email | Email address to store on the scale |

For a home network, set *Enterprise Wifi* to `no` and fill in only the name, password and scale ID.

Then:

1. Click **📏 Save & Upload Settings**. The app checks the required fields, sends the settings to the transceiver, and saves them to `scale_config.json`.
2. Click **✅ Confirm Transfer** to send the transfer command that pushes the uploaded settings to the scale.

> The transceiver must be connected for Save & Upload to work. If it isn't, nothing is uploaded **or saved locally**.

### Calibration factor
Enter a number (decimals are fine) and click **Update Calibration**. The value is sent to the scale and saved to `scale_config.json`.

### Time zone
The **Detected Timezone** line shows your computer's time zone and UTC offset. Pick the scale's time zone from the list and click **Update Time**. The app works out the current UTC offset for that zone, sends it to the scale, and saves the zone name.

> On first run the list starts at **UTC**, not the detected zone, so select your zone before clicking Update Time.

### Live output
The right-hand panel shows every line the scale sends, keeping the last 1,000 lines.

- **⏸️ Stop Output** — pauses reading from the scale
- **▶️ Restart Output** — resumes reading
- **🧹 Clear Output** — clears the panel

---

## Serial command reference

All commands are plain text sent at 115200 baud.

| Action | Command sent |
|---|---|
| Handshake | `Welcome to IWM\r\n` (reply must contain `Welcome to IWM`) |
| Upload settings | `configfile,upload,` followed by `key:value` pairs separated by `\r`, ending with `\r\n` |
| Confirm transfer | `configfile,transfer,\n` |
| Calibration | `cal,<factor>\r\n` |
| Time zone | `gmt,<offset in whole hours>\r\n` (e.g. `gmt,-4`) |

Keys sent in the upload: `WPA_Encryption`, `ssid`, `EAP_PASSWORD`, `EAP_ANONYMOUS_IDENTITY`, `EAP_IDENTITY`, `EAP_USERNAME`, `UID`, `Email_Address`. Calibration and time zone are sent with their own commands, not in the upload.

---

## Config file

`scale_config.json` stores the last values you saved, and they're filled into the form the next time you open the app:

```json
{
  "WPA_Encryption": "yes",
  "ssid": "",
  "EAP_PASSWORD": "",
  "EAP_ANONYMOUS_IDENTITY": "",
  "EAP_IDENTITY": "",
  "EAP_USERNAME": "",
  "UID": "",
  "Email_Address": "",
  "Calibration": "",
  "Timezone": "UTC"
}
```

> ⚠️ **Security:** The Wi-Fi password is stored in this file as **plain text**. For eduroam, that's usually your personal university password. Don't share the file, don't commit it to Git (add `scale_config.json` to `.gitignore`), and delete it from shared lab computers when you're done.

---

## Known limitations

- **Whole-hour offsets only.** Time zones with half-hour offsets are rounded down, e.g. Newfoundland (UTC−3:30) is sent as `-4` and India (UTC+5:30) as `5`.
- **Daylight saving isn't automatic.** The offset sent is the one in effect at that moment, so click **Update Time** again after the clocks change.
- **Time zone defaults to UTC** on first run instead of the detected zone.
- **Port scanning writes to every serial port.** The handshake text is sent to each port it tries, including other serial devices you have plugged in.
- **Output isn't read while paused.** Lines sent while output is stopped may be lost.
- **Errors are printed to the console** during port scanning, so run the app from a terminal when troubleshooting.

---

## Troubleshooting

| Problem | Things to check |
|---|---|
| `❌ No suitable transceiver found.` | Check the cable and power; close any other program using the port (serial monitor, Thonny, Arduino IDE); click **Refresh Port**. |
| Detection is slow or unreliable | Unplug other USB serial devices so only the transceiver is scanned. |
| Settings form is empty on launch | You started the app from a different folder, so it didn't find `scale_config.json`. |
| Scale won't join Wi-Fi after upload | Check *Enterprise Wifi* is set correctly for the network; check for typos; if the password has commas or colons, test whether the scale firmware handles them. |
| Scale time is off by an hour | Clocks changed for daylight saving since you last sent it — click **Update Time** again. |

---

## Credits

Developed by **Scott Read** and **Akash Kolla** ([ak654063@dal.ca](mailto:ak654063@dal.ca)) — Innovative Waste Management Research Laboratory, Dalhousie University, 2025.
