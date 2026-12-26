import "./globals.css";

export const metadata = {
  title: "Bizyro AI – Agency Control Panel",
  description: "Autonomous Search Growth Platform (SEO + AEO + GEO)",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
