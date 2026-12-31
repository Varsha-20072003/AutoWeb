"""Editable starting points. Nothing is activated by opening a template."""
from .model import Job


def templates():
    def daily(name):
        return Job(name).trigger("weekdays",time="09:00")

    def handoff(job):
        return job.step("handoff",destination="Microsoft 365 Copilot",message="Review this result and highlight exceptions.")

    read = lambda name: Job(name,source="Inbox/input.csv").step("read")
    portal = dict(version=2,url="https://example.invalid/",steps=[
        {"action":"each"},{"action":"fill","css":"#id","variable":"row.id","approval":"edit"},
        {"action":"click","css":"#submit","expect":"Saved","approval":"submit"},{"action":"end"}])
    jobs = [
        Job("First report").step("sample").step("group",key="region",column="amount").export_excel("report.xlsx"),
        handoff(Job("Copilot SQL assistant").watch_folder("Inbox","*.sql").sql_lab(browser="edge",limit=1000)),
        handoff(Job("Copilot Python assistant").watch_folder("Inbox","*.py").step("python",args=[])),
        daily("Daily SQL report").sql_lab("Inbox/query.sql",browser="edge",limit=10000).validate().export_excel("daily.xlsx"),
        Job("Multi stage SQL pipeline").sql_lab("Inbox/stages.sql",create=False,each=True,limit=1000),
        read("Excel reconciliation").step("compare",file="Inbox/prior.xlsx",key="id").export_excel("changes.xlsx"),
        daily("Report downloader").step("download",url="https://example.invalid/",css="#download",name="report.csv"),
        read("Bulk portal entry").validate(["id"],key="id").step("web",flow=portal,approvals=["edit","submit"]),
        Job("Desktop routine").step("desktop",action="focus",app=r"C:\Windows\System32\notepad.exe",title="Untitled - Notepad"),
        Job("File organizer").watch_folder("Inbox","*.csv").step("copy",name="report.csv").archive_input(),
        read("Data quality monitor").validate(["id"],key="id").export_excel("checked.xlsx"),
        Job("Weekly consolidation").trigger("weekdays",time="17:00",days=[4]).step("combine",folder="Inbox",pattern="*.csv").export_excel("weekly.xlsx"),
        read("Exception processor").step("filter",column="status",equals="Failed").export_excel("exceptions.xlsx"),
        daily("Website monitor").step("monitor",url="https://example.invalid/",css="body",contains="Ready"),
        Job("End of day routine").trigger("after",job="daily-sql-report").archive_input().step("handoff",destination="Local",message="Review daily totals."),
    ]
    return [j.spec for j in jobs]
