import { redirect } from "next/navigation";

/** The profile moved into the settings page. */
export default function AccountPage() {
  redirect("/settings?tab=profile");
}
