# Copyright (c) Digital Substrate 2026, All rights reserved.
"""A constructor gives dsviper a native value as it is, at dsviper's own speed, and unwraps it
only if dsviper refuses it. That is right only where dsviper, reading a generated object found
in the value through its Python protocol, builds the value unwrapping would have built: the
runtime decides it from the type, and these tests hold dsviper to it."""

import inspect
import unittest
import dsviper
import features
from features import containers as c
from features.demo import data
from features._codegen.container import _as_given
from features._codegen.proxy import wrap

GENERATED = [cls for module in (c, data) for cls in vars(module).values()
             if inspect.isclass(cls) and cls.__module__ == module.__name__
             and hasattr(cls, "wrap_value") and hasattr(cls, "type")]


def built(type_, value):
    try:
        return dsviper.Value.create(type_, value)
    except (dsviper.ViperError, TypeError):
        return None


class TestAsGiven(unittest.TestCase):

    def test_what_dsviper_takes_as_it_is_is_what_unwrapping_builds(self):
        fuzzer = dsviper.Fuzzer(features.definitions())
        compared = 0
        for _ in range(20):
            for cls in GENERATED:
                type_ = cls.type()
                if not _as_given(type_):
                    continue
                value = fuzzer.fuzz(type_)
                generated = cls.wrap_value(value)
                for outer, given, unwrapped in ((type_, generated, value),
                                                (dsviper.TypeVector(type_), [generated], [value])):
                    taken = built(outer, given)
                    if taken is not None:
                        self.assertEqual(taken, dsviper.Value.create(outer, unwrapped), cls.__name__)
                        compared += 1
        self.assertGreater(compared, 0, "dsviper took no generated object as it is: nothing was compared")

    def test_what_dsviper_takes_as_it_is_in_a_field_is_what_unwrapping_builds(self):
        fuzzer = dsviper.Fuzzer(features.definitions())
        compared = 0
        for _ in range(20):
            for cls in GENERATED:
                type_ = cls.type()
                if type_.type_code() != "struct" or not _as_given(type_):
                    continue
                value = dsviper.ValueStructure.cast(fuzzer.fuzz(type_))
                given, unwrapped = {}, {}
                for field in type_.fields():
                    element = value.at(field.name())
                    unwrapped[field.name()] = element
                    given[field.name()] = wrap(element)
                taken = built(type_, given)
                if taken is not None:
                    self.assertEqual(taken, dsviper.Value.create(type_, unwrapped), cls.__name__)
                    compared += 1
        self.assertGreater(compared, 0, "dsviper took no structure as it is: nothing was compared")

    def test_a_structure_is_read_field_by_field(self):
        self.assertTrue(_as_given(data.StructureS.type()))
        self.assertFalse(_as_given(data.StructureVariantKeys.type()))
        self.assertFalse(_as_given(data.StructureU.type()))

    def test_an_xarray_read_through_its_protocol_is_another_value(self):
        value = c.XArray_of_double([1.0, 2.0])
        self.assertFalse(_as_given(value.type()))
        self.assertNotEqual(built(value.type(), value), value.unwrap_value())

    def test_a_variant_read_through_a_protocol_takes_another_alternative(self):
        either = dsviper.TypeVariant([dsviper.TypeVector(dsviper.Type.DOUBLE),
                                      dsviper.TypeVector(dsviper.Type.UINT8)])
        value = c.Vector_of_uint8([1, 2])
        self.assertNotEqual(built(either, value), dsviper.Value.create(either, value.unwrap_value()))

    def test_a_variant_or_an_xarray_anywhere_is_unwrapped_first(self):
        for cls in (c.Variant2_of_string_or_uint8, c.Optional_of_Variant2_of_string_or_uint8,
                    c.Optional_of_XArray_of_int8, c.XArray_of_Demo_StructureS):
            self.assertFalse(_as_given(cls.type()), cls.__name__)

    def test_an_any_refuses_a_generated_object_so_it_is_unwrapped(self):
        value = c.Vector_of_uint8([1, 2])
        self.assertTrue(_as_given(c.Optional_of_Any.type()))
        self.assertIsNone(built(dsviper.Type.ANY, value))
        self.assertIsNone(built(dsviper.Type.ANY, [value]))
        self.assertEqual(c.Optional_of_Any(value).unwrap_value(),
                         dsviper.Value.create(c.Optional_of_Any.type(), value.unwrap_value()))

    def test_dsviper_reads_a_set_from_an_iterator_and_spends_it(self):
        elements = iter([1, 2])
        dsviper.Value.create(c.Set_of_int8.type(), elements)
        self.assertIsNone(next(elements, None))
        self.assertTrue(_as_given(c.Set_of_int8.type()))
        self.assertFalse(_as_given(c.Optional_of_Set_of_int8.type()))

    def test_a_generator_is_read_once(self):
        s1, s2 = data.StructureS(f_string="a"), data.StructureS(f_string="b")
        self.assertEqual(len(c.Set_of_Demo_StructureS(s for s in (s1, s2))), 2)
        self.assertEqual(len(c.Vector_of_Demo_StructureS(s for s in (s1, s2))), 2)

    def test_a_value_holding_generated_objects_is_unwrapped_when_refused(self):
        s = data.StructureS(f_float=1.5, f_string="a")
        self.assertEqual(c.Vector_of_Demo_StructureS([s, {"f_float": 2.5, "f_string": "b"}]).unwrap_value(),
                         dsviper.ValueVector(c.Vector_of_Demo_StructureS.type(),
                                             [s.unwrap_value(), {"f_float": 2.5, "f_string": "b"}]))

    def test_a_wrong_value_raises_as_before(self):
        with self.assertRaises(dsviper.ViperError):
            c.Vector_of_double([1.0, "x"])


if __name__ == "__main__":
    unittest.main()
