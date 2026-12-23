import { ProtectedWorkspace } from "@/components/protected-workspace";
import { ProblemDetail } from "@/components/problems/problem-detail";
import { uuidPattern } from "@/lib/auth";
import { notFound } from "next/navigation";
export const metadata = { title: "Problem details" };
export default async function Page({ params }: PageProps<"/problems/[id]">) {
  const { id } = await params;
  if (!uuidPattern.test(id)) notFound();
  return (
    <ProtectedWorkspace path={`/problems/${id}`}>
      <ProblemDetail id={id} />
    </ProtectedWorkspace>
  );
}
