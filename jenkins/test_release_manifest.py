"""Synthetic fixtures only. Original Build 12 replay is a separate offline check."""
import copy
import unittest
from unittest.mock import patch

from affected import TARGETS
import release_manifest as rm

REV = "a" * 40
NEXT = "b" * 40
DEPLOYMENT = dict(chart=dict(name="libraflow", version="0.1.0", path=rm.CHART, gitTree=REV),
                  configuration={k + "ValuesSha256": "0"*64 for k in ("base", "dev", "prod", "exporter")})


def fixture(services=TARGETS, revision=REV, base=None, build=12, helm=True):
    targets = sorted(services)
    selection = dict(build=targets, test=sorted(set(targets) | ({"loan-export"} if helm else set())),
                     head=revision, base=base, deferred=False, helm=helm)
    trivy = dict(Version="fixture", VulnerabilityDB=dict(UpdatedAt="2026-12-15T00:00:00Z"))
    result = dict(selection=selection, build=build, deployment=copy.deepcopy(DEPLOYMENT),
                  security=dict(checks=dict.fromkeys(rm.report_names(selection), 0), trivy=trivy,
                                selectionSha256=rm.checksum(selection)),
                  rows=[], images={})
    for service in targets:
        repo, tag = rm.identity(service, revision)
        media = "application/vnd.oci.image.manifest.v1+json"
        config = "sha256:" + rm.checksum([revision, service])
        raw = rm.canonical(dict(schemaVersion=2, mediaType=media,
                                config=dict(digest=config), layers=[]))
        digest = "sha256:" + rm.sha(raw)
        result["images"][service] = dict(registryId=rm.REGISTRY.split(".")[0], repositoryName=repo,
                                         imageId=dict(imageTag=tag, imageDigest=digest),
                                         imageManifestMediaType=media, imageManifest=raw.decode())
        result["rows"].append(dict(commit=revision, service=service, tag=f"{rm.REGISTRY}/{repo}:{tag}",
                                   digest=digest, configDigest=config))
    return result


class Manifest(unittest.TestCase):
    def setUp(self):
        self.proof = fixture()
        self.seed = rm.generate(self.proof, None)

    def test_initial_inventory(self):
        self.assertEqual(set(self.seed["components"]), set(TARGETS))
        self.assertEqual(len({c["repository"] for c in self.seed["components"].values()}), 5)
        self.assertIsNone(self.seed["previousManifestSha256"])

    def test_incremental_single_multiple_and_original_provenance(self):
        for changed in (["book-service"], ["user-service", "loan-export"]):
            child = rm.generate(fixture(changed, NEXT, REV, 13, False), self.seed)
            self.assertEqual(child["previousManifestSha256"], rm.checksum(self.seed))
            for name, entry in child["components"].items():
                if name in changed:
                    self.assertEqual(entry["sourceRevision"], NEXT)
                    self.assertEqual(entry["publication"]["jenkins"]["build"], 13)
                else:
                    self.assertEqual(entry, self.seed["components"][name])

    def test_helm_only_changes_config_without_images(self):
        proof = fixture([], NEXT, REV, 13)
        proof["deployment"]["configuration"]["devValuesSha256"] = "7"*64
        candidate = rm.generate(proof, self.seed)
        self.assertEqual(candidate["components"], self.seed["components"])
        self.assertEqual(candidate["changedComponents"], [])
        self.assertNotEqual(candidate["configuration"], self.seed["configuration"])

    def test_duplicate_missing_unknown_or_incomplete_publications(self):
        for value in ("duplicate", "missing", "unknown", "selection", "incomplete-seed"):
            proof = fixture()
            if value == "duplicate":
                proof["rows"].append(proof["rows"][0])
            if value == "missing":
                proof["rows"].pop()
            if value == "unknown":
                proof["rows"][0]["service"] = "surprise"
            if value == "selection":
                proof["selection"]["build"] = ["frontend"] * 2
            if value == "incomplete-seed":
                proof = fixture(["frontend"])
            with self.subTest(value=value), self.assertRaises(ValueError):
                rm.generate(proof, None)
        with self.assertRaises(ValueError):
            rm.parse('{"tag":"one","tag":"two"}')

    def test_unexpected_registry_repository_tag_source_and_digest(self):
        for name, value in (("registryId", "000000000000"), ("repositoryName", "foreign"),
                            ("imageManifest", "{}")):
            proof = fixture()
            proof["images"]["book-service"][name] = value
            with self.subTest(name=name), self.assertRaises(ValueError):
                rm.generate(proof, None)
        for key, value in (("tag", "latest"), ("commit", NEXT), ("digest", "sha256:bad"),
                           ("configDigest", None), ("configDigest", "sha256:" + "0"*64)):
            proof = fixture()
            proof["rows"][0][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                rm.generate(proof, None)

    def test_manifest_and_config_distinct(self):
        for row in self.proof["rows"]:
            entry = self.seed["components"][row["service"]]
            self.assertTrue(entry["imageRef"].endswith("@" + row["digest"]))
            self.assertNotEqual(entry["manifestDigest"], entry["configDigest"])
        row = self.proof["rows"][0]
        row["digest"], row["configDigest"] = row["configDigest"], row["digest"]
        with self.assertRaises(ValueError):
            rm.generate(self.proof, None)

    def test_schema_is_enforced(self):
        for path, bad in (("schemaVersion", True), ("jenkins", {}), ("extra", 42)):
            with self.subTest(path=path), self.assertRaises(ValueError):
                rm.validate({**self.seed, path: bad})
        with patch.dict(rm.SCHEMA["properties"]["schemaVersion"], const=2):
            with self.assertRaises(ValueError):
                rm.generate(self.proof, None)

    def test_exporter_restrictions(self):
        exporter = self.seed["components"]["loan-export"]
        self.assertTrue(exporter["tag"].startswith("exporter-git-"))
        self.assertEqual(exporter["eligibleEnvironments"], ["PROD"])
        self.assertEqual(exporter["repository"], self.seed["components"]["loan-service"]["repository"])
        exporter["eligibleEnvironments"] = ["DEV", "PROD"]
        with self.assertRaises(ValueError):
            rm.validate(self.seed)
        exporter["eligibleEnvironments"] = ["PROD"]
        self.seed["loanExporterPromotion"]["automaticPromotion"] = True
        with self.assertRaises(ValueError):
            rm.validate(self.seed)

    def test_security_reports_must_be_complete_and_empty(self):
        for bad in ({}, {**self.proof["security"]["checks"], "frontend-scan.txt": 1}):
            with self.assertRaises(ValueError):
                rm.generate({**self.proof, "security": dict(checks=bad)}, None)

    def test_identical_bytes_and_checksum_under_reordering(self):
        expected = rm.artifacts(self.seed)
        self.proof["rows"].reverse()
        self.proof["images"] = dict(reversed(self.proof["images"].items()))
        actual = rm.artifacts(rm.generate(self.proof, None))
        self.assertEqual(expected, actual)
        self.assertEqual(rm.sha(actual["release-manifest.json"]),
                         actual["release-manifest.sha256"].decode().split()[0])
