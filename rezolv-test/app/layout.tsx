import type { Metadata } from "next"
import "./globals.css"

export const metadata: Metadata = {
  title: "Rezolv — Test Frontend",
  description: "Test UI for Rezolv Django API",
}

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode
}>) {
  return (
    <html lang="en" className="h-full">
      <body className="min-h-full bg-gray-950 text-white">{children}</body>
    </html>
  )
}
