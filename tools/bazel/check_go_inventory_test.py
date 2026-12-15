import tempfile
import unittest
from pathlib import Path

from check_go_inventory import check_inventory


QUERY = """<query>
  <rule class="go_library" name="//pkg/example:example">
    <list name="srcs"><label value="//pkg/example:example.go"/></list>
  </rule>
  <rule class="go_test" name="//pkg/example:example_test">
    <list name="srcs"><label value="//pkg/example:example_test.go"/></list>
  </rule>
  <rule class="go_test" name="//pkg/example:example_test_pure_binary">
    <list name="srcs"><label value="//pkg/example:example_test.go"/></list>
    <list name="embed"><label value="//pkg/example:example"/></list>
  </rule>
  <rule class="dependency_boundary_test" name="//pkg/example:example_test_dependency_test">
    <label name="target" value="//pkg/example:example_test_pure_binary"/>
  </rule>
</query>"""


class InventoryTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.package = self.root / "pkg/example"
        self.package.mkdir(parents=True)
        (self.package / "example.go").touch()
        (self.package / "example_test.go").touch()

    def test_complete_inventory(self):
        self.assertEqual(check_inventory(self.root, QUERY), [])

    def test_new_package_and_test_cannot_escape(self):
        (self.root / "internal/new").mkdir(parents=True)
        (self.root / "internal/new/new.go").touch()
        (self.package / "new_test.go").touch()
        errors = check_inventory(self.root, QUERY)
        self.assertEqual(len(errors), 2)
        self.assertIn("internal/new/new.go", errors[0])
        self.assertIn("pkg/example/new_test.go", errors[1])

    def test_native_wrapper_cannot_replace_lightweight_test(self):
        query = QUERY.replace('name="target"', 'name="wrong_target"')
        self.assertIn("missing CGO-disabled dependency check", check_inventory(self.root, query)[0])

    def test_test_source_in_library_is_not_test_coverage(self):
        query = QUERY.replace('value="//pkg/example:example.go"', 'value="//pkg/example:omitted_test.go"')
        (self.package / "omitted_test.go").touch()
        self.assertTrue(any("omitted_test.go" in error for error in check_inventory(self.root, query)))

    def test_production_only_package_requires_cgo_disabled_build(self):
        query = QUERY.replace("</query>", """
          <rule class="go_library" name="//internal/new:new">
            <list name="srcs"><label value="//internal/new:new.go"/></list>
          </rule>
        </query>""")
        (self.root / "internal/new").mkdir(parents=True)
        (self.root / "internal/new/new.go").touch()
        errors = check_inventory(self.root, query)
        self.assertEqual(len(errors), 1)
        self.assertIn("production library is not covered", errors[0])

    def test_compile_only_target_cannot_hide_omitted_test(self):
        query = QUERY.replace(
            '<list name="srcs"><label value="//pkg/example:example_test.go"/></list>',
            '<list name="srcs"/>',
            1,
        )
        self.assertTrue(any("example_test.go: missing" in error for error in check_inventory(self.root, query)))


if __name__ == "__main__":
    unittest.main()
