import { AuthPage } from "@/components/auth";

export const metadata = { title: "تسجيل الدخول", robots: { index: false } };
export default function Page() { return <AuthPage mode="login" />; }
