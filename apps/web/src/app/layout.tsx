import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "TipLabs 2.0 — DNA Elementar Studio",
  description: "Estúdio multi-agente com 3 Checkpoints Humanos e renderização Remotion 1080p.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="pt-BR" className="dark">
      <body className="min-h-screen bg-[#090b10] text-zinc-100 antialiased">
        {children}
      </body>
    </html>
  );
}
