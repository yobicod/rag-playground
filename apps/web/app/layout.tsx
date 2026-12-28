import type { Metadata } from "next";
import "./style.css";

export const metadata: Metadata = { title: "Policy Library" };

export default function Layout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
