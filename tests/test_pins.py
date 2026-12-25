"""A map pin lives as long as its incident (issue 3). The setup function is read out of geo_location.py and run with
stand-ins, so no Home Assistant is needed."""
import ast
import asyncio
import pathlib
import types
import unittest

_SOURCE = (pathlib.Path(__file__).resolve().parent.parent / "custom_components" / "emergencyapi" / "geo_location.py").read_text()
_FN = next(n for n in ast.parse(_SOURCE).body if isinstance(n, ast.AsyncFunctionDef) and n.name == "async_setup_entry")


class Pin:
    def __init__(self, _coordinator, incident_id):
        self.incident_id = incident_id

    async def async_remove(self, force_remove=False):
        assert force_remove
        World.shown.discard(self.incident_id)


class World:
    shown: set = set()

    def __init__(self, registered=()):
        World.shown = set()
        self.registered = [types.SimpleNamespace(domain=d, entity_id=e) for d, e in registered]
        self.listeners, self.unloads = [], []
        self.coordinator = types.SimpleNamespace(incidents=[], async_add_listener=self._listen)

    def _listen(self, listener):
        self.listeners.append(listener)
        return lambda: self.listeners.remove(listener)

    def setup(self):
        registry = types.SimpleNamespace(async_remove=lambda e: self.registered.__setitem__(slice(None), [r for r in self.registered if r.entity_id != e]))
        er = types.SimpleNamespace(async_get=lambda _h: registry, async_entries_for_config_entry=lambda _r, _e: list(self.registered))
        hass = types.SimpleNamespace(data={"emergencyapi": {"entry": self.coordinator}}, async_create_task=asyncio.run)
        entry = types.SimpleNamespace(entry_id="entry", async_on_unload=self.unloads.append)
        scope = {"er": er, "DOMAIN": "emergencyapi", "callback": lambda f: f, "EmergencyAPIGeoLocation": Pin,
                 "HomeAssistant": object, "ConfigEntry": object, "AddEntitiesCallback": object, "EmergencyAPICoordinator": object}
        exec(compile(ast.Module([_FN], []), "geo_location.py", "exec"), scope)
        coroutine = scope["async_setup_entry"](hass, entry, lambda pins: World.shown.update(p.incident_id for p in pins))
        try:
            coroutine.send(None)
        except StopIteration:
            pass

    def poll(self, *ids):
        self.coordinator.incidents = [{"id": i} for i in ids]
        for listener in self.listeners:
            listener()
        return World.shown


class Pins(unittest.TestCase):
    def test_a_pin_goes_with_its_incident_and_comes_back_with_it(self):
        w = World()
        w.setup()
        self.assertEqual(w.poll("a", "b"), {"a", "b"})
        self.assertEqual(w.poll("b", "c"), {"b", "c"})
        self.assertEqual(w.poll(), set())
        self.assertEqual(w.poll("a"), {"a"})

    def test_the_pins_an_earlier_version_registered_are_cleared_and_nothing_else(self):
        w = World([("geo_location", "geo_location.old"), ("sensor", "sensor.nearby_incidents"), ("geo_location", "geo_location.old_2"), ("binary_sensor", "binary_sensor.emergency_alert")])
        w.setup()
        self.assertEqual([r.entity_id for r in w.registered], ["sensor.nearby_incidents", "binary_sensor.emergency_alert"])

    def test_nothing_listens_after_the_entry_is_unloaded(self):
        w = World()
        w.setup()
        self.assertEqual(len(w.listeners), 1)
        for unload in w.unloads:
            unload()
        self.assertEqual(w.listeners, [])

    def test_a_pin_has_no_unique_id_so_it_is_never_registered(self):
        self.assertNotIn("unique_id =", _SOURCE)


if __name__ == "__main__":
    unittest.main()
