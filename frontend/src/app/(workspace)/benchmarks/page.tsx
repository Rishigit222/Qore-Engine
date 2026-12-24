import { ProtectedWorkspace } from "@/components/protected-workspace";
import { PageHeading } from "@/components/shell";
import { Benchmarks } from "@/components/analysis/benchmarks";
export const metadata = { title: "Benchmarks" };
export default function Page() {
  return (
    <ProtectedWorkspace path="/benchmarks">
      <PageHeading
        title="Benchmarks"
        description="Compare measured runtime, outcomes and recorded routing metrics."
      />
      <Benchmarks />
    </ProtectedWorkspace>
  );
}
