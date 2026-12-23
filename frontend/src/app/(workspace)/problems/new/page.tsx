import { ProtectedWorkspace } from "@/components/protected-workspace";
import { ProblemCreate } from "@/components/problems/problem-create";
export const metadata = { title: "New problem" };
export default function Page() {
  return (
    <ProtectedWorkspace path="/problems/new">
      <ProblemCreate />
    </ProtectedWorkspace>
  );
}
