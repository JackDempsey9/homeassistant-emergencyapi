# DataQuoll for Home Assistant

**Last updated:** 2026-12-25

**DataQuoll (formerly EmergencyAPI)** -- same integration, same API key, same entities; only the name and the web address have changed.

Real-time Australian emergency incident data from every state and territory in your Home Assistant. Bushfires, floods, storms, cyclones, earthquakes, and more.

Powered by [DataQuoll](https://dataquoll.io) -- official government feeds, normalised into one API.

## What you get

- **Map pins** for every active incident near your home (geo_location entities)
- **Alert sensor** that turns ON when an emergency is within your configured radius (binary_sensor)
- **Incident count** and **nearest emergency distance** sensors for dashboards
- **Every state and territory**: NSW, VIC, QLD, SA, WA, TAS, ACT, NT + national data

## Installation

### HACS (recommended)

1. Open HACS in your Home Assistant
2. Search for "DataQuoll"
3. Click Install
4. Restart Home Assistant

### Manual

1. Download the latest release from [GitHub Releases](https://github.com/JackDempsey9/homeassistant-emergencyapi/releases)
2. Copy `custom_components/emergencyapi/` to your HA `custom_components/` directory
3. Restart Home Assistant

## Setup

1. Get a **free API key** at [dataquoll.io/signup](https://dataquoll.io/signup) (no credit card)
2. In Home Assistant: Settings > Devices & Services > Add Integration > Search "DataQuoll"
3. Enter your API key and set your monitoring radius (default: 50 km)

## Entities

| Entity | Type | What it shows |
|--------|------|---------------|
| `geo_location.<incident title>` | Geo Location | Each incident as a pin on the HA map, with source `emergencyapi`. Attributes include `distance` (km), `warning_level`, `warning_level_stated` and `location_precision`. |
| `binary_sensor.emergency_alert` | Binary Sensor | ON when any incident exists within your radius. OFF when clear. Attributes: `incident_count`, `incomplete`, `nearest_distance` (km), `nearest_location_precision`, `max_severity`, `max_warning_level`, `max_warning_level_stated`. |
| `sensor.nearby_incidents` | Sensor | Count of active incidents within your radius, up to 500. Attributes: `max_severity`, `incomplete`. |
| `sensor.nearest_emergency` | Sensor | Distance to the nearest incident (km). Attributes: `title`, `event_type`, `severity`, `warning_level`, `warning_level_stated` and `location_precision` of that incident. |

Home Assistant makes each entity ID from the entity's name when the integration is first set up, so these are the usual IDs. If another entity already had the same ID, yours ends in `_2`. To see your IDs, open Settings > Devices & Services > Entities and search for DataQuoll. Each map pin's ID comes from the incident's title when it first appears, or from the incident's ID when it has no title. A map pin is temporary: from v1.0.6 it is removed when its incident leaves the list, and it is not in the entity registry.

## Example automations

### Send a notification when an emergency is nearby

```yaml
automation:
  - alias: "Emergency Alert Notification"
    trigger:
      - platform: state
        entity_id: binary_sensor.emergency_alert
        to: "on"
    action:
      - service: notify.mobile_app_your_phone
        data:
          title: "Emergency Alert"
          message: >
            {% set km = states('sensor.nearest_emergency') %}
            {{ state_attr('sensor.nearest_emergency', 'title') or 'An incident' }}
            {% if km not in ['unknown', 'unavailable'] %}is {{ km }} km away.{% else %}is within your radius.{% endif %}
            Warning level: {{ state_attr('sensor.nearest_emergency', 'warning_level') or 'not given' }}
```

### Turn on a red light during emergencies

```yaml
automation:
  - alias: "Emergency Red Light"
    trigger:
      - platform: state
        entity_id: binary_sensor.emergency_alert
    action:
      - choose:
          - conditions:
              - condition: state
                entity_id: binary_sensor.emergency_alert
                state: "on"
            sequence:
              - service: light.turn_on
                target:
                  entity_id: light.warning_light
                data:
                  color_name: red
                  brightness: 255
          - conditions:
              - condition: state
                entity_id: binary_sensor.emergency_alert
                state: "off"
            sequence:
              - service: light.turn_off
                target:
                  entity_id: light.warning_light
```

### Voice announcement via Google Home

```yaml
automation:
  - alias: "Emergency Voice Alert"
    trigger:
      - platform: state
        entity_id: binary_sensor.emergency_alert
        to: "on"
    condition:
      - condition: state
        entity_id: binary_sensor.emergency_alert
        attribute: max_warning_level
        state: "emergency_warning"
    action:
      - service: tts.google_translate_say
        data:
          entity_id: media_player.living_room_speaker
          message: >
            {% set km = states('sensor.nearest_emergency') %}
            There is an emergency warning within your radius.
            {% if km not in ['unknown', 'unavailable'] %}The nearest incident is {{ km }} kilometres away.{% endif %}
```

## FAQ

**Why is severity Unknown?**
Since DataQuoll v1.105.0 (October 2026), `severity`, `urgency` and `certainty` carry only what the agency states, and most agencies state none, so they read `Unknown`. Use the warning level (`warning_level` on the nearest sensor, `max_warning_level` on the alert sensor): it is the Australian Warning System level the agency states.

**Why is the warning level empty?**
A warning level is shown only as the agency states it. `warning_level_stated` (on each incident and the nearest sensor) says why a level is there or not:

- `stated`: the agency gives this level.
- `not_stated`: the agency gives no warning level for this incident, for example a road closure or an ambulance job. Some of these records already carry no level. The rest show `none` until DataQuoll's Stage C (planned for 11 January 2027, see dataquoll.io/changelog), and from then on DataQuoll leaves the level out for them too.
- `not_confirmed`: DataQuoll cannot confirm the level the agency gives, so it leaves the level out.

`max_warning_level` on the alert sensor is the highest level an agency states for the incidents within your radius. From v1.0.5 an incident whose agency gives no level does not hide the levels of the others. When no agency states a level, the maximum is `none` while DataQuoll still shows `none` on those incidents, and empty after Stage C, with `max_warning_level_stated` set to `not_stated`. The maximum is also empty when a level cannot be confirmed and no stated level is an Emergency Warning. `max_warning_level_stated` is then `not_confirmed`.

The maximum covers incidents only. Warning areas (for example SA SES, WA DFES and TAS warnings) are not part of the nearby incidents DataQuoll sends by default, so they are not counted here.

The integration asks for up to 500 incidents at a time. If 500 or more are within your radius, the incident count stops at 500 and `incomplete` is `true` on the alert sensor and the count sensor. The maximum is then empty with `not_confirmed` unless a stated Emergency Warning is among the 500, because an incident left out could hold a higher level.

**How is the distance worked out?**
From v1.0.5 the integration works it out itself. It is the straight line distance in km from the home location set in Home Assistant (Settings > System > General) to the incident. For an area, such as a fire boundary, it is the point DataQuoll gives for that area. An incident with no location has no distance, and the nearest sensor skips it. Before v1.0.5 every distance showed as unknown.

Some incidents are placed only at the centre of a council area or a postcode. Their `location_precision` is `lga` or `postcode`. A distance to that centre would not say how far away the incident is, so these incidents have no distance and are never the nearest. They still show on the map. `location_precision` (`nearest_location_precision` on the alert sensor) tells you how exact a location is, for example `exact`, `street` or `locality`.

DataQuoll finds an area when any part of it is within your radius. The distance is measured to the area's point, not its nearest edge, so an area can show a distance larger than your radius.

The home location is read when the integration starts. After you change it, reload the integration (Settings > Devices & Services > DataQuoll, then Reload from its menu) so the search and the distances use the new location.

**Why did the name change?**
EmergencyAPI is now DataQuoll. Nothing else changed: your API key, the entities, and your automations all keep working. The integration's internal name is still `emergencyapi`, so your existing entities and their IDs stay as they were.

**How much does it cost?**
Nothing, on the default settings. DataQuoll's free tier allows 5,000 API calls per calendar month, resetting on the 1st (UTC). At the default 10-minute interval the integration uses 144 calls a day, about 4,464 a month, which stays inside the free tier.

Shorter intervals do not fit. At 5 minutes it uses 288 calls a day, about 8,928 a month, which runs out of allowance around the middle of the month. If you want to poll faster than 10 minutes, that is what the paid tiers are for (Starter A$9 for 25,000 a month, Developer A$29 for 80,000).

**What data sources does this use?**
Official government feeds including CFS, RFS, CFA, DFES, TFS, QFES, ACT ESA, NT PFES, BOM, Geoscience Australia, and DEA satellite hotspots. Full list at [dataquoll.io/api/v1/attribution](https://dataquoll.io/api/v1/attribution).

**How often does it update?**
Every 10 minutes by default. Configurable from 2 to 60 minutes, either during setup or afterwards from the integration's Configure option.

**I installed this before v1.0.2 and my key hit the monthly cap. What happened?**
Versions before 1.0.2 defaulted to a 5-minute interval, which does not fit the free tier. That default was our mistake. Updating to 1.0.2 or later moves any install polling faster than 10 minutes up to 10 automatically, so the fix is just to update. Your allowance resets on the 1st of each month either way.

**Does it work outside Australia?**
No. DataQuoll covers Australian emergencies only.

## Data attribution

Emergency data is sourced from Australian government agencies under various Creative Commons licences. Full attribution details at [dataquoll.io/attribution](https://dataquoll.io/attribution).

## Links

- [DataQuoll](https://dataquoll.io)
- [API Documentation](https://dataquoll.io/docs)
- [Get a free API key](https://dataquoll.io/signup)
- [Report an issue](https://github.com/JackDempsey9/homeassistant-emergencyapi/issues)
