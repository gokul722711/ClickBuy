import "./globals.css";

export const metadata = {
  title: "ClickBuy — Multi-Vendor Marketplace",
  description: "Centralized multi-vendor e-commerce marketplace.",
};

/**
 * Root application layout for ClickBuy.
 * @param {object} props
 * @param {import('react').ReactNode} props.children
 */
export default function RootLayout({ children }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
