"""auto_spec.py picks a prop's stand-in by whole words of the model's file name, never by a substring."""

import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "adapters", "zombie-zone-maps"))
os.environ["GSBSP_PATH"] = os.path.join(HERE, "..")
import auto_spec  # noqa: E402

WANT = {
    # "car" inside another word
    "cardboard_box001a": "furniture_cardboard_box_closed", "cardboardbox08a": "furniture_cardboard_box_closed",
    "pushcart01a": "survival_box-open", "laundry_cart002": "survival_box-open", "carparts_tire01a": None,
    "car_battery01": None, "st_car_hoist": None, "cargo_container01": None, "garbage_milkcarton001a": None,
    "traincar_seats001": None, "playground_carousel01": None,
    "car001a_hatchback": "cars_sedan", "car005b_physics": "cars_sedan", "car_nuke": "cars_sedan",
    # the other keys inside other words
    "streetsign001c": None, "streetlight_traffic_rev": None, "turntable": None, "tire001b_truck": None,
    "refinery_02_skybox": None, "xbox": None, "toilet_door_01a": None,
    # compounds and variant letters that are still the thing
    "bananatree": "nature_tree_default", "ot_gianttree01": "nature_tree_default", "am_metalshelfc": "furniture_bookcase_closed",
    "bookshelf2": "furniture_bookcase_closed", "footlocker01_open": "furniture_bookcase_closed_doors",
    "furniturearmchair001a": "furniture_chair", "prison_bedframe001b": "furniture_bed_single",
    "bankdepobox": "survival_box", "boxes_frontroom": "survival_box", "trashdumpster01a": "roads_dumpster",
    "barrelwarning": "survival_barrel", "oildrum001": "survival_barrel", "truck002a_cab": "cars_truck",
}


class PropWords(unittest.TestCase):
    def test_whole_words(self):
        got = {name: auto_spec.prop_id("models/props_x/%s.mdl" % name) for name in WANT}
        self.assertEqual(got, WANT)


if __name__ == "__main__":
    unittest.main()
