"""AC-801/804: separate purposes, explicit audience and date precision."""
from django.test import SimpleTestCase
from .relationship_timing import empty_date

def y(value):
    return {**empty_date(),"precision":"year","low":value,"wording":str(value)}

class PlacePolicyTests(SimpleTestCase):
    def data(self,**overrides):
        return {"original":"Fictional private place","private_lat":"-17.825165","private_lon":"31.033510",
                "start":y(1970),"end":empty_date(),"end_state":"unknown","source":"Fictional evidence",
                "precision":"private","country":"","area":"","public_lat":"","public_lon":"","confirmed_area":False,**overrides}

    def test_burial_and_death_place_require_deceased(self):
        from .place_policy import normalize_place
        for kind in ("death","burial"):
            for status in ("living","unknown"):
                with self.assertRaises(ValueError):normalize_place(kind,status,self.data())
            self.assertEqual(normalize_place(kind,"deceased",self.data())["original"],"Fictional private place")
        self.assertTrue(normalize_place("memorial","living",self.data()))
        with self.assertRaises(ValueError):normalize_place("move","deceased",self.data(end=y(1975),end_state="ended"))

    def test_precise_location_never_automatically_shared(self):
        from .place_policy import normalize_place
        private=normalize_place("residence","living",self.data())
        self.assertEqual(private["precision"],"private")
        self.assertIsNone(private["public_lat"])
        shared=normalize_place("residence","living",self.data(precision="area",country="Zimbabwe",area="Harare",public_lat="-17.8",public_lon="31.0",confirmed_area=True))
        self.assertEqual(shared["public_lat"],"-17.8")
        for kw in ({"confirmed_area":False},{"public_lat":"-17.825165"},{"public_lon":""},{"precision":"country"},{"country":""}):
            data=self.data(precision="area",country="Zimbabwe",area="Harare",public_lat="-17.8",public_lon="31.0",confirmed_area=True)
            data.update(kw)
            with self.assertRaises(ValueError):normalize_place("residence","living",data)
        self.assertIsNone(normalize_place("residence","living",self.data(precision="country",country="Zimbabwe"))["public_lat"])
        self.assertIsNone(normalize_place("residence","living",self.data(precision="area",country="Zimbabwe",area="Former district"))["public_lat"])

    def test_residences_use_explicit_interval_not_move_or_burial(self):
        from .place_policy import place_at
        from .temporal import INCLUDED,EXCLUDED,UNCERTAIN
        self.assertEqual(place_at("residence",1969,y(1970),empty_date(),"ongoing"),EXCLUDED)
        self.assertEqual(place_at("residence",1970,y(1970),empty_date(),"ongoing"),INCLUDED)
        self.assertEqual(place_at("residence",1980,y(1970),y(1980),"ended"),EXCLUDED)
        self.assertEqual(place_at("residence",1980,y(1970),empty_date(),"unknown"),UNCERTAIN)
        self.assertEqual(place_at("burial",1980,y(1975),empty_date(),"unknown"),INCLUDED)
