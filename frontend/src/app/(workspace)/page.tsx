import { ProtectedWorkspace } from "@/components/protected-workspace";
import { PageHeading } from "@/components/shell";
import { Preview } from "@/components/preview";
export const metadata = { title: "Overview" };
export default function Overview() {
  return (
    <ProtectedWorkspace path="/">
      <PageHeading
        title="Overview"
        description="Job activity and independent verification"
        action={<div className="timestamp">23 Dec 2026 · 10:02 UTC</div>}
      />
      <Preview />
    </ProtectedWorkspace>
  );
}
