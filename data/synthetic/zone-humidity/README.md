# Synthetic zone humidity dataset

Hourly humidity and temperature from three storage zones of the CrunchCo warehouse, and which component is kept in which zone. **All of it is invented.** It supplements the contest dataset and replaces nothing in it.

Why it exists: the contest data has outdoor weather only. Outdoor humidity can raise an alert, but it cannot say which room the damp air reached or which stock to look at. A warehouse answers that with zone sensors, so this dataset supplies them.

| File | Rows | Content |
|---|---|---|
| `zones.csv` | 3 | `zoneId`, `locationId`, `name`, `kind` (dock, ambient, cool), `temperatureSetpoint` (degrees C), `source` |
| `readings.csv` | 243 | `zoneId`, `observedAt` (UTC hour), `humidity` (percent), `temperature` (degrees C), `source` |
| `item_zones.csv` | 16 | `itemId` (component id from the contest data), `zoneId`, `source` |
| `dataset.json` | | Name, version, seed, period and the column descriptions above in machine-readable form |

Period: 2026-12-08 00:00 to 2026-12-11 08:00 UTC, the snapshot time. Seed: 20261211. Licence: MIT, like the rest of the repository.

## How it is generated

```bash
python3 tools/generate_zone_humidity.py            # rewrites these files, byte for byte
python3 tools/generate_zone_humidity.py --seed 7 --out /tmp/other
```

For each zone and hour, the moisture in the zone's air (held as a dew point) drifts toward the outdoor dew point: 45 % of the gap per hour on the dock with its open doors, 10 % in the ambient racking, 3 % in the cool room. The zone keeps its own temperature, pulled slightly toward outdoors. Relative humidity follows from the two by the Magnus formula, with small sensor noise. Outdoor weather is the same synthetic series the weather mock serves. Item locations are a seeded shuffle: two items on the dock, four in the cool room, ten in ambient racking.

What the data shows: a cold foggy night on 9 December (92 % outdoors) leaves every zone dry, because cold air holds little water. A warm wet front on 11 December saturates the 9-degree dock within hours while the other rooms stay below 50 %.

## How Decision Clock uses it

- `make bootstrap` loads the files into three custom SCO objects created through SCO's Data Model API: `StorageZone`, `ZoneHumidityReading`, `StorageZoneItem` (Data API paths `/storagezones`, `/zonehumidityreadings`, `/storagezoneitems`).
- `GET /decisionclock/api/humidity/zones` gives each zone's latest reading and a state: *inspect* after three consecutive hours above the 75 % threshold in the last day, *watch* after any, otherwise *ok*. For zones that are not ok it lists the shippable lots kept there, first to expire first.
- The interface shows this under the warehouse figures, next to the outdoor humidity alert.

A test regenerates the dataset and compares it with these files, so they cannot drift from the generator.
