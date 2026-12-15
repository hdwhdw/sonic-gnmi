"""Regression tests for transitive lightweight dependency rejection."""

load("@bazel_skylib//lib:unittest.bzl", "analysistest", "asserts")
load("@io_bazel_rules_go//go:def.bzl", "go_library")
load("//tools/bazel:lightweight_test.bzl", "dependency_boundary_test")

def _reject_native_impl(ctx):
    env = analysistest.begin(ctx)
    asserts.expect_failure(env, "imports native SONiC package")
    return analysistest.end(env)

def _reject_cgo_impl(ctx):
    env = analysistest.begin(ctx)
    asserts.expect_failure(env, "enables cgo")
    return analysistest.end(env)

_reject_native_test = analysistest.make(_reject_native_impl, expect_failure = True)
_reject_cgo_test = analysistest.make(_reject_cgo_impl, expect_failure = True)

def boundary_tests():
    for name, importpath, cgo in [
        ("native", "github.com/Azure/sonic-mgmt-common/translib", False),
        ("cgo", "boundary/cgo", True),
    ]:
        go_library(
            name = name + "_fixture",
            srcs = ["testdata/boundary.go"],
            importpath = importpath,
            cgo = cgo,
            tags = ["manual"],
        )
        go_library(
            name = name + "_consumer",
            srcs = ["testdata/boundary.go"],
            importpath = "boundary/" + name + "/consumer",
            deps = [":" + name + "_fixture"],
            tags = ["manual"],
        )
        dependency_boundary_test(
            name = name + "_boundary_failure_test",
            target = ":" + name + "_consumer",
            tags = ["manual"],
        )
    _reject_native_test(
        name = "reject_native_dependency_test",
        target_under_test = ":native_boundary_failure_test",
        tags = ["lightweight"],
    )
    _reject_cgo_test(
        name = "reject_cgo_dependency_test",
        target_under_test = ":cgo_boundary_failure_test",
        tags = ["lightweight"],
    )
