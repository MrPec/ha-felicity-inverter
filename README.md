# Felicity Inverter (local) for Home Assistant

Reads a **Felicity Solar hybrid inverter** directly from its USB WiFi stick over the local network. No cloud, no extra hardware, no Node-RED.

Tested with a 3-phase inverter that reports `Type 81 / SubType 12818` through a stick with hostname `FLS_BL602-xxxxxx`, and with a single-phase IVEM6048 (`Type 80 / SubType 13322`) with one FLA48100 battery on RS485.

## How it works

The stick listens on TCP port `53970`. The integration sends the ASCII command `wifilocalMonitor:get dev real infor`, reads the answer and acknowledges with `.`. The answer is one JSON object for the inverter, followed by one object per battery pack (`Type 112`) that the inverter reaches over RS485; the objects come back to back and the stick keeps the socket open, so the integration reads until the line is quiet for half a second. Every poll uses a fresh connection, default interval 15 s.

The transport is the same one used by [xpoh697/FelicityESS](https://github.com/xpoh697/FelicityESS) for Felicity batteries. That integration maps battery packs (`Type 112`) connected to their own stick; this one maps the inverter fields and the packs the inverter reports.

## Installation

HACS → three dots → *Custom repositories* → `https://github.com/MrPec/ha-felicity-inverter`, category *Integration*. Install, restart Home Assistant, then *Settings → Devices & services → Add integration → Felicity Inverter (local)* and enter the stick's IP.

Give the stick a fixed DHCP lease.

## Entities

| Entity | Source field | Notes |
|---|---|---|
| PV power | `PV[2]` summed | W, all MPPTs |
| PV1 power / voltage / current | `PV[2][0]`, `PV[0][0]`/10, `PV[1][0]`/10 | PV2 disabled by default |
| Grid voltage L1-L3, current L1-L3, frequency, power | `ACin` | grid side |
| Output current L1-L3, power, apparent power | `ACout` | load side, voltage/frequency disabled by default |
| Load | `lPerc` | % of rating |
| Inverter temperature, Temperature 2 | `Temp[0][0]`/10, `Temp[0][3]`/10 | |
| Work mode / warning / fault code | `workM`, `warn`, `fault` | diagnostic, raw codes |
| Active warnings | `warn` bits | text, e.g. `Phase sequence error` |
| Fault / Warning | `fault != 0` / any `warn` bit | binary, problem; attributes list the bits |
| Phase sequence error | `warn` bit 25 | binary, problem |
| Battery voltage / current / power | `Batt[0][0]`/1000, `Batt[1][0]`/10, `Batt[2][0]` | as measured by the inverter, negative while discharging; only when the answer has `Batt` |
| Battery, Battery temperature | `Batsoc[0][0]`/100, `BatTem` | % and °C |

### Battery packs

Every pack object becomes its own device, `Felicity Battery <ModAddr>`, identified by the pack serial.

| Entity | Source field | Notes |
|---|---|---|
| Voltage, Current | `BattList[0][0]`/1000, `BattList[1][0]`/10 | negative current while discharging |
| State of charge, State of health | `BatsocList[0][0]`/100, `BatsocList[0][1]`/10 | % |
| Capacity | `BatsocList[0][2]`/1000 | Ah |
| Max / Min cell voltage | `BMaxMin[0][0]`/1000, `BMaxMin[0][1]`/1000 | V |
| Temperature, Temperature 2 | `Templist[0][0]`/10, `Templist[0][1]`/10 | |
| Charge / Discharge voltage limit | `BLVolCu[0][0]`/10, `BLVolCu[0][1]`/10 | diagnostic |
| Charge / Discharge current limit | `BLVolCu[1][0]`/10, `BLVolCu[1][1]`/10 | diagnostic |
| State / Fault / Warning code | `Bstate`, `BBfault`, `BBwarn` | diagnostic, raw codes |

The scaling matches FelicityESS and was checked on a FLA48100: 16 cells at 3.24 V against 51.84 V pack voltage, 100 Ah capacity, limits 57.6 V / 48.0 V / 100 A. On that unit the pack reports `BatcelList` and `BtemList` as zeros, so single cells are not mapped.

A pack that starts answering later gets its device on the next poll. The device of a pack that no longer answers can be deleted from its device page.

### Warning bits

Bit *n* of `warn` matches warning code *n* on the inverter display. This is verified for bit 25: a T-REX-10KHP3G01 with two swapped grid phases showed a flashing `25` on the LCD and had bit 25 set; after swapping L2/L3 the bit cleared, `workM` went from 3 to 5 and the inverter synchronised to the grid. While bit 25 is set the inverter does not feed the grid and throttles PV to its own consumption.

Names for 7 (low battery) and 9 (overload) come from the warning table of the manual. Other bits are shown as `Warning bit <n>`; on the test unit bits 4 and 6 were set while the app showed *CommOffline* (no smart meter) and *Derating by voltage*.
| WiFi signal | stick `rssi` | disabled by default |

There are no energy counters in the realtime answer. For the Energy dashboard create an **Integral** helper (Riemann sum, left method, kWh) on *PV power*.

The mapping is derived from observed values and the field layout; codes for `workM`, `warn` and `fault` are not decoded yet. The diagnostics download contains the raw snapshot with serial numbers redacted. Please open an issue with one if your model reports different values.

## Development

`pip install -r requirements_test.txt`, then `pytest`. The tests replay a recorded answer through a fake stick on localhost.

## License

MIT
