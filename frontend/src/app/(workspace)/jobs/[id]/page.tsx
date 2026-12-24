import { ProtectedWorkspace } from "@/components/protected-workspace";
import { JobDetail } from "@/components/jobs/job-detail";
import { uuidPattern } from "@/lib/auth";
import { notFound } from "next/navigation";
export const metadata = { title: "Job details" };
export default async function Page({ params }: PageProps<"/jobs/[id]">) {
  const { id } = await params;
  if (!uuidPattern.test(id)) notFound();
  return (
    <ProtectedWorkspace path={`/jobs/${id}`}>
      <JobDetail id={id} />
    </ProtectedWorkspace>
  );
}
