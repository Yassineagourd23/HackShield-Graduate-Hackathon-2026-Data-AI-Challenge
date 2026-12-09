import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "VeriClaim Shield | Multimodal Explainable Claims Arbitration",
  description:
    "AXA HackShield Graduate Hackathon 2026 — Multimodal Insurance Claim Verification, Blind Arbiter & Fraud Triage Prototype by Yassine Agourd & Omar Chekroun.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="fr">
      <body className="antialiased min-h-screen bg-slate-50 text-slate-900">
        {children}
      </body>
    </html>
  );
}
