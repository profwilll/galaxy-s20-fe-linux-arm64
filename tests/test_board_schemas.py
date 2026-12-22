"""The schema check must not accept an absent, changed or additional diagnostic."""
import unittest

from tools import board_schemas as schemas


def diagnostic(name, **changes):
    item = dict(type="validation", level="error", node=schemas.VENUS,
                schema=schemas.BINDING, compatible="qcom,sm8250-venus",
                property_path=[name], schema_path=["properties", name, "maxItems"])
    return {**item, **changes}


class SchemaCheck(unittest.TestCase):
    def test_baseline_accepts_only_the_pinned_mismatch(self):
        names = diagnostic("power-domain-names")
        domains = diagnostic("power-domains")
        schemas.check_venus([names, domains], "baseline")
        for errors in ([], [domains], [domains, domains], [names, domains, domains],
                       [names, dict(domains, node="/soc@0")], [dict(names, type="unmatched"), domains],
                       [names, dict(domains, level="warning")], [names, dict(domains, schema="other")],
                       [names, dict(domains, schema_path=["minItems"])]):
            with self.subTest(errors=errors), self.assertRaises(ValueError):
                schemas.check_venus(errors, "baseline")

    def test_corrected_binding_and_negative_control(self):
        err = diagnostic("power-domain-names", property_path=["power-domain-names", 3],
                         schema_path=["properties", "power-domain-names", "items", 3, "const"])
        schemas.check_venus([err], "control")
        schemas.check_venus([], "corrected")
        for errors, phase in [([], "control"), ([err], "corrected"), ([err, err], "control"),
                              ([dict(err, property_path=["power-domains"])], "control"),
                              ([dict(err, property_path=["power-domain-names", "3"])], "control"),
                              (None, "corrected"), ([], "other")]:
            with self.subTest(phase=phase), self.assertRaises(ValueError):
                schemas.check_venus(errors, phase)


if __name__ == "__main__":
    unittest.main()
