"""Check that Bazel includes every Go source under the canonical package roots."""

import argparse
from pathlib import Path
import xml.etree.ElementTree as ET


ROOTS = ("internal", "pkg", "cmd")
NATIVE_TESTS = {
    "//cmd/telemetry:telemetry_test_binary",
    "//internal/adaptors/dbconfig:dbconfig_test_binary",
}
NATIVE_LIBRARIES = {
    "//cmd/telemetry:telemetry_lib",
    "//internal/adaptors/dbconfig:dbconfig",
}


def check_inventory(root, query):
    rules = {rule.attrib["name"]: rule for rule in ET.fromstring(query).findall("rule")}
    declared = set()
    checked_libraries = set()
    errors = []
    for label, rule in rules.items():
        kind = rule.attrib["class"]
        if kind not in ("go_library", "go_test"):
            continue
        if kind == "go_test" and label.endswith("_pure_binary"):
            for attribute in ("embed", "deps"):
                checked_libraries.update(
                    dependency.attrib["value"]
                    for dependency in rule.findall(f"./list[@name='{attribute}']/label")
                )
            continue
        if kind == "go_test":
            tags = {tag.attrib["value"] for tag in rule.findall("./list[@name='tags']/string")}
            if "manual" in tags:
                public = rules.get(label.removesuffix("_binary"))
                if public is None or label == label.removesuffix("_binary"):
                    errors.append(f"{label}: manual test has no runnable test wrapper")
                    continue
        for source in rule.findall("./list[@name='srcs']/label"):
            source_label = source.attrib["value"]
            if source_label.startswith("//"):
                directory, name = source_label[2:].split(":", 1)
                if name.endswith(".go") and (kind == "go_test" or not name.endswith("_test.go")):
                    declared.add(str(Path(directory) / name))
        if kind != "go_test" or label in NATIVE_TESTS:
            continue
        public = label.removesuffix("_binary")
        guard = rules.get(public + "_dependency_test")
        expected = public + "_pure_binary"
        target = None if guard is None else guard.find("./label[@name='target']")
        if target is None or target.attrib["value"] != expected:
            errors.append(f"{label}: use lightweight_go_test (missing CGO-disabled dependency check)")

    for label, rule in rules.items():
        if rule.attrib["class"] == "go_library" and label not in NATIVE_LIBRARIES | checked_libraries:
            errors.append(f"{label}: production library is not covered by a lightweight test's CGO-disabled build")
    for directory in ROOTS:
        for source in sorted((root / directory).rglob("*.go")):
            relative = source.relative_to(root).as_posix()
            if relative not in declared:
                errors.append(f"{relative}: missing from a Bazel Go {'test' if source.name.endswith('_test.go') else 'target'}")
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--query", type=Path, required=True, help="bazel query --output=xml result")
    args = parser.parse_args()
    errors = check_inventory(Path(__file__).resolve().parents[2], args.query.read_text())
    if errors:
        raise SystemExit("\n".join(errors))
    print("All canonical Go packages and test files are declared in Bazel with lightweight dependency checks.")


if __name__ == "__main__":
    main()
