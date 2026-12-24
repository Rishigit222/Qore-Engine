import { ProtectedWorkspace } from "@/components/protected-workspace";
import { PageHeading } from "@/components/shell";
import { JobList } from "@/components/jobs/job-list";
export const metadata = { title: "Jobs" };
export default function Page() {
  return (
    <ProtectedWorkspace path="/jobs">
      <PageHeading
        title="Jobs"
        description="Inspect queued executions, live status and recorded evidence."
      />
      <JobList />
    </ProtectedWorkspace>
  );
}
