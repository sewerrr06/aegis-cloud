import "@xyflow/react/dist/style.css";
import "./style.css";
export const metadata = { title: "Aegis Cloud | Orbit Commerce" };
export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
