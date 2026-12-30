import { AuthPage } from "@/components/auth";

export const metadata = { title: "حساب جديد", robots: { index: false } };
export default function Page() { return <AuthPage mode="register" />; }
