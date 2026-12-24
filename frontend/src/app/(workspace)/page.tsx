import { ProtectedWorkspace } from "@/components/protected-workspace";
import { PageHeading } from "@/components/shell";
import { Overview as ActivityOverview } from "@/components/jobs/overview";
export const metadata = { title: "Overview" };
export default function Overview() {
  return (
    <ProtectedWorkspace path="/">
      <PageHeading
        title="Overview"
        description="Job activity and independent verification"
      />
      <ActivityOverview />
    </ProtectedWorkspace>
  );
}
