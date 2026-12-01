import contextlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import fslp_map  # noqa: E402

FIXTURE = ROOT / "examples" / "fsl-pm-fixture"
FIELD = "field:MaintenancePlan.Visit_Window_Days__c"


def run(root, *args):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = fslp_map.main(["--root", str(root), *args])
    return code, out.getvalue()


def run_json(root, *args):
    code, out = run(root, "--json", *args)
    return json.loads(out)


def git(cwd, *args):
    env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, env=env)


class FixtureCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.project = self.tmp / "project"
        shutil.copytree(FIXTURE, self.project, ignore=shutil.ignore_patterns(".fslp"))

    def tearDown(self):
        # Git marks its objects read-only, which Windows refuses to delete.
        def writable(func, path, _):
            os.chmod(path, 0o700)
            func(path)
        shutil.rmtree(self.tmp, onerror=writable)


class ImpactTest(FixtureCase):
    def test_field_references_across_metadata_types(self):
        rep = run_json(self.project, "impact", "MaintenancePlan.Visit_Window_Days__c")
        direct = {r["component"] for r in rep["direct"]}
        self.assertEqual({
            "apex:MaintenanceWindowService", "apex:WorkOrderTriggerHandler", "cmdt:Generation_Setting.Default",
            "field:MaintenancePlan.Window_End_Hours__c", "flow:Set_Appointment_Window", "lwc:maintenanceWindowBadge",
            "permset:FSL_Maintenance_Planner", "vr:MaintenancePlan.Visit_Window_Positive",
        }, direct)
        for r in rep["direct"]:
            self.assertRegex(r["location"], r"^fsl-maintenance/.+:\d+$")
        modes = {r["component"]: r["breaks"] for r in rep["direct"]}
        self.assertEqual("schema-import", modes["lwc:maintenanceWindowBadge"])
        self.assertEqual("access", modes["permset:FSL_Maintenance_Planner"])
        self.assertEqual("config", modes["cmdt:Generation_Setting.Default"])

    def test_dynamic_soql_is_reached_through_configuration(self):
        rep = run_json(self.project, "impact", "Visit_Window_Days__c")
        indirect = {r["component"]: r for r in rep["indirect"]}
        self.assertEqual("reads_config", indirect["apex:GenerationAuditJob"]["kind"])
        org = {r["component"] for r in rep["needs_org_check"]}
        self.assertIn("apex:GenerationAuditJob", org)
        self.assertIn("cmdt:Generation_Setting.Default", org)

    def test_work_order_generation_context(self):
        rep = run_json(self.project, "impact", FIELD)
        pm = rep["processes"]["preventive-maintenance-generation"]["components"]
        names = {c["component"] for c in pm}
        self.assertTrue({"trigger:WorkOrderTrigger", "flow:Set_Appointment_Window", "apex:WorkOrderTriggerHandler"} <= names)
        self.assertIn("trigger:WorkOrderTrigger", rep["untested"])
        self.assertEqual(["apex:MaintenanceWindowServiceTest"], rep["tests"]["apex:MaintenanceWindowService"])

    def test_undeclared_package_dependency(self):
        graph = fslp_map.build(self.project)
        finding = graph["findings"][0]
        self.assertEqual(("apex:WorkOrderRouting", "apex:MaintenanceWindowService"), (finding["src"], finding["dst"]))
        self.assertIn("does not declare a dependency on FSL Maintenance", finding["detail"])

    def test_explain_orders_the_generation_path(self):
        rep = run_json(self.project, "explain", "--process", "preventive-maintenance-generation")
        steps = [(s["component"], s["order_hint"]) for s in rep["steps"]]
        self.assertEqual([("trigger:WorkOrderTrigger", 2), ("flow:Set_Appointment_Window", 5)], steps)

    def test_managed_package_reference_is_flagged(self):
        graph = fslp_map.Graph(fslp_map.build(self.project))
        self.assertIn("managed", graph.nodes["apex:AppointmentScheduler"]["flags"])
        self.assertIn("managed:FSL.ScheduleService", {e["dst"] for e in graph.out["apex:AppointmentScheduler"]})


class RenameScenarioTest(FixtureCase):
    def test_diff_finds_references_outside_the_change(self):
        git(self.project, "init", "-q")
        git(self.project, "add", "-A")
        git(self.project, "commit", "-qm", "base")
        git(self.project, "apply", str(FIXTURE / "rename.patch"))
        rep = run_json(self.project, "diff")
        self.assertEqual(["MaintenancePlan.Visit_Window_Days__c"], rep["removed_fields"])
        removed = rep["removed_impact"]
        outside = {r["component"] for r in removed["direct"] if r["in_diff"] is False}
        self.assertEqual({
            "cmdt:Generation_Setting.Default", "field:MaintenancePlan.Window_End_Hours__c", "flow:Set_Appointment_Window",
            "lwc:maintenanceWindowBadge", "permset:FSL_Maintenance_Planner", "vr:MaintenancePlan.Visit_Window_Positive",
        }, outside)
        self.assertEqual({"apex:GenerationAuditJob"}, {r["component"] for r in removed["indirect"]})
        flow = next(r for r in removed["direct"] if r["component"] == "flow:Set_Appointment_Window")
        self.assertTrue(flow["location"].endswith("Set_Appointment_Window.flow-meta.xml:10"))
        changed = {r["component"] for r in rep["changed_impact"]["direct"]}
        self.assertIn("trigger:WorkOrderTrigger", changed)
        self.assertIn("apex:WorkOrderRouting", changed)


class ParserTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        (self.tmp / "sfdx-project.json").write_text(json.dumps({"packageDirectories": [{"path": "force-app", "default": True}]}))
        self.src = self.tmp / "force-app/main/default"
        (self.src / "classes").mkdir(parents=True)
        (self.src / "objects/Asset/fields").mkdir(parents=True)
        (self.src / "objects/Asset/fields/Serial_Ref__c.field-meta.xml").write_text("<CustomField><type>Text</type></CustomField>")

    def tearDown(self):
        # Git marks its objects read-only, which Windows refuses to delete.
        def writable(func, path, _):
            os.chmod(path, 0o700)
            func(path)
        shutil.rmtree(self.tmp, onerror=writable)

    def write(self, name, body):
        (self.src / "classes" / name).write_text(body)

    def edges_from(self, node):
        g = fslp_map.Graph(fslp_map.build(self.tmp))
        return g, [e for e in g.out.get(node, [])]

    def test_comments_are_ignored_and_strings_are_dynamic(self):
        self.write("A.cls", "public class A {\n // Serial_Ref__c in a comment\n void x(SObject s){ s.get('Serial_Ref__c'); }\n}")
        g, edges = self.edges_from("apex:A")
        refs = [e for e in edges if e["dst"] == "field:Asset.Serial_Ref__c"]
        self.assertEqual(1, len(refs))
        self.assertEqual(3, refs[0]["line"])
        self.assertIn("dynamic", refs[0]["flags"])
        self.assertEqual("runtime", refs[0]["mode"])

    def test_relationship_paths_and_literals_in_soql(self):
        self.write("B.cls", "public class B {\n void x(){\n List<WorkOrder> w = [SELECT Asset.Serial_Ref__c FROM WorkOrder WHERE Status = 'Serial_Ref__c' AND CreatedDate = LAST_N_DAYS:3];\n }\n}")
        g, edges = self.edges_from("apex:B")
        dsts = {e["dst"] for e in edges}
        self.assertIn("field:Asset.Serial_Ref__c", dsts)
        self.assertIn("field:WorkOrder.AssetId", dsts)
        self.assertNotIn("field:WorkOrder.LAST_N_DAYS", dsts)
        literal = [e for e in edges if e["dst"] == "field:Asset.Serial_Ref__c" and "dynamic" in e["flags"]]
        self.assertEqual([], literal, "a value inside a SOQL string literal is not a field reference")

    def test_custom_field_used_but_not_defined_is_flagged(self):
        self.write("C.cls", "public class C {\n void x(){ Object o = [SELECT Gone__c FROM Asset]; }\n}")
        g, edges = self.edges_from("apex:C")
        self.assertIn("not_in_source", g.nodes["field:Asset.Gone__c"]["flags"])
        self.assertIn("uses_missing", g.nodes["apex:C"]["flags"])

    def test_incremental_refresh_reparses_only_changed_files(self):
        self.write("D.cls", "public class D {}")
        self.write("E.cls", "public class E {}")
        first = fslp_map.build(self.tmp)
        self.assertEqual(3, len(first["meta"]["changed"]))
        second = fslp_map.build(self.tmp)
        self.assertEqual([], second["meta"]["changed"])
        self.write("E.cls", "public class E { void x(){ D d; } }")
        third = fslp_map.build(self.tmp)
        self.assertEqual(["force-app/main/default/classes/E.cls"], third["meta"]["changed"])
        self.assertIn("apex:D", {e["dst"] for e in fslp_map.Graph(third).out["apex:E"]})
        (self.src / "classes" / "D.cls").unlink()
        fourth = fslp_map.build(self.tmp)
        self.assertEqual(["force-app/main/default/classes/D.cls"], fourth["meta"]["removed"])


class CliTest(FixtureCase):
    def test_html_embeds_the_map(self):
        code, out = run(self.project, "html")
        self.assertEqual(0, code)
        page = (self.project / ".fslp" / "map.html").read_text()
        payload = page.split('<script id="data" type="application/json">', 1)[1].split("</script>", 1)[0]
        data = json.loads(payload)
        self.assertIn(FIELD, {n["id"] for n in data["graph"]["nodes"]})
        self.assertTrue(data["processes"]["processes"])

    def test_unknown_name_suggests_matches(self):
        with self.assertRaises(SystemExit) as ctx:
            run(self.project, "impact", "Visit_Window")
        self.assertIn("Did you mean", str(ctx.exception))

    def test_outside_a_project(self):
        empty = Path(tempfile.mkdtemp())
        try:
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                self.assertEqual(2, fslp_map.main(["--root", str(empty), "build"]))
        finally:
            shutil.rmtree(empty)

    def test_runs_as_a_script_from_a_checkout(self):
        out = subprocess.run([sys.executable, str(ROOT / "tools" / "fslp_map"), "--root", str(self.project), "search", "Window"],
                             capture_output=True, text=True, check=True)
        self.assertIn("field:MaintenancePlan.Visit_Window_Days__c", out.stdout)


if __name__ == "__main__":
    unittest.main()
