import { ProtectedWorkspace } from "@/components/protected-workspace";
import { PageHeading } from "@/components/shell";
import { ThemePicker } from "@/components/theme-picker";
export const metadata = { title: "Settings" };
export default function Settings() {
  return (
    <ProtectedWorkspace path="/settings">
      <PageHeading
        title="Settings"
        description="Choose how the workspace looks on this device."
      />
      <section className="panel pad appearance">
        <h2>Appearance</h2>
        <p className="mt-2 mb-6">
          System follows your device’s light or dark preference.
        </p>
        <ThemePicker expanded />
      </section>
    </ProtectedWorkspace>
  );
}
