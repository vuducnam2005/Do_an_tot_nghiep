import type { Metadata } from "next";
import { OrganizationView } from "@/components/organization/organization-view";
import { getServerAuthState } from "@/lib/auth/server";

export const metadata: Metadata = {
  title: "Chi nhánh & cửa hàng",
};

export default async function OrganizationPage() {
  const auth = await getServerAuthState();
  const permissions =
    auth.status === "authenticated" ? auth.user.permissions : [];

  const role = auth.status === "authenticated" ? auth.user.role : "viewer";
  const currentUser = auth.status === "authenticated" ? auth.user : null;

  return (
    <OrganizationView
      canManageOrg={permissions.includes("org:manage")}
      canManageUsers={permissions.includes("users:manage")}
      currentUserRole={role}
      currentUser={currentUser}
    />
  );
}
