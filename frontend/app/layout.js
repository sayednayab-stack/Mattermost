import "./globals.css";

export const metadata = {
  title: "Rezolv — Dashboard",
  description: "IRROPS management dashboard",
};

export default function RootLayout({ children }) {
  return (
    <html lang="en">
      <body>
        <div className="app">
          <nav className="nav-bar" style={{ marginBottom: 0, borderBottom: "none" }}>
            <div className="nav-links">
              <a href="/" className="nav-link">
                📊 Dashboard
              </a>
              <a href="/pax" className="nav-link">
                🎫 PAX Sessions
              </a>
              <a href="/staff" className="nav-link">
                👥 Staff
              </a>
            </div>
          </nav>
        </div>
        {children}
      </body>
    </html>
  );
}
