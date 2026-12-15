"""Service-free Go tests with enforced dependency and CGO-disabled build checks."""

load("@io_bazel_rules_go//go:def.bzl", "go_test")
load("//tools/bazel:native_test.bzl", "uninlined_go_test")

_BoundaryInfo = provider(fields = ["violations"])

def _boundary_impl(target, ctx):
    violations = []
    transitive = []
    if ctx.rule:
        importpath = getattr(ctx.rule.attr, "importpath", "")
        if importpath.startswith((
            "github.com/sonic-net/sonic-gnmi/swsscommon",
            "github.com/Azure/sonic-mgmt-common",
            "github.com/sonic-net/sonic-mgmt-common",
        )):
            violations.append("%s imports native SONiC package %s" % (target.label, importpath))
        if getattr(ctx.rule.attr, "cgo", False):
            violations.append("%s enables cgo" % target.label)
        if target.label == Label("//tools/bazel:test_runtime"):
            violations.append("%s provisions native test services" % target.label)
        for attribute in ["deps", "embed", "srcs", "data", "actual"]:
            value = getattr(ctx.rule.attr, attribute, [])
            for dependency in value if type(value) == "list" else [value]:
                if type(dependency) == "Target" and _BoundaryInfo in dependency:
                    transitive.append(dependency[_BoundaryInfo].violations)
    return [_BoundaryInfo(violations = depset(violations, transitive = transitive))]

_boundary = aspect(
    implementation = _boundary_impl,
    attr_aspects = ["deps", "embed", "srcs", "data", "actual"],
)

def _dependency_boundary_test_impl(ctx):
    target = ctx.attr.target
    violations = target[_BoundaryInfo].violations.to_list()
    if violations:
        fail("Lightweight dependency boundary violated:\n" + "\n".join(sorted(violations)))
    executable = ctx.actions.declare_file(ctx.label.name + ".sh")
    ctx.actions.write(executable, "#!/bin/sh\nexit 0\n", is_executable = True)
    return [DefaultInfo(
        executable = executable,
        # Materialize the CGO-disabled test binary, not just its analysis graph.
        runfiles = ctx.runfiles(transitive_files = target[DefaultInfo].files),
    )]

dependency_boundary_test = rule(
    implementation = _dependency_boundary_test_impl,
    test = True,
    attrs = {"target": attr.label(mandatory = True, aspects = [_boundary])},
)

def lightweight_go_test(name, uninlined = False, tags = [], **kwargs):
    """Run Go assertions directly and compile the same tests without CGO."""
    tags = tags + ["lightweight"]
    runner = uninlined_go_test if uninlined else go_test
    runner(
        name = name,
        race = "on",
        gc_linkopts = ["-extldflags", "-no-pie"],
        tags = tags,
        **kwargs
    )
    go_test(
        name = name + "_pure_binary",
        pure = "on",
        race = "off",
        tags = ["manual"],
        **kwargs
    )
    dependency_boundary_test(
        name = name + "_dependency_test",
        target = ":" + name + "_pure_binary",
        tags = tags,
    )
