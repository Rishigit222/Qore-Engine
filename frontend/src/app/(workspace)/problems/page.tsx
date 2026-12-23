import { ProtectedWorkspace } from "@/components/protected-workspace";
import { ProblemList } from "@/components/problems/problem-list";
export const metadata = { title: "Problems" };
export default function Page() {
  return (
    <ProtectedWorkspace path="/problems">
      <ProblemList />
    </ProtectedWorkspace>
  );
}
