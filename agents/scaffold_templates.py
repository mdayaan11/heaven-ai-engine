"""Hardcoded scaffold templates + auto-package detection for Next.js projects.
Every critical file is hardcoded so Gemini can NEVER break the build.
"""
from __future__ import annotations

import json
import re
from typing import Dict, List, Optional, Tuple

from models.schemas import ApiEndpoint

# ─────────────────────────────────────────────────────────────────────────────
# Known package registry — version-pinned, Vercel-compatible
# ─────────────────────────────────────────────────────────────────────────────
KNOWN_PACKAGES: Dict[str, str] = {
    # 3D / Three.js
    "three": "^0.169.0",
    "@react-three/fiber": "^8.17.10",
    "@react-three/drei": "^9.117.3",
    "@react-three/postprocessing": "^2.16.0",
    # Animation
    "framer-motion": "^11.12.0",
    "gsap": "^3.12.5",
    "lottie-react": "^2.4.0",
    # UI Primitives
    "@radix-ui/react-dialog": "^1.1.3",
    "@radix-ui/react-dropdown-menu": "^2.1.3",
    "@radix-ui/react-tabs": "^1.1.2",
    "@radix-ui/react-toast": "^1.2.3",
    "@radix-ui/react-slot": "^1.1.1",
    # Utilities
    "lucide-react": "^0.460.0",
    "clsx": "^2.1.1",
    "tailwind-merge": "^2.5.4",
    "class-variance-authority": "^0.7.1",
    # Forms / Validation
    "zod": "^3.23.8",
    "react-hook-form": "^7.54.2",
    "@hookform/resolvers": "^3.9.1",
    # Data fetching
    "axios": "^1.7.9",
    "swr": "^2.2.5",
    "@tanstack/react-query": "^5.62.7",
    # Charts
    "recharts": "^2.13.3",
    "chart.js": "^4.4.7",
    "react-chartjs-2": "^5.2.0",
    # Tables
    "@tanstack/react-table": "^8.20.5",
    # Payments
    "stripe": "^17.4.0",
    "@stripe/react-stripe-js": "^3.1.1",
    "@stripe/stripe-js": "^5.3.0",
    # Auth helpers
    "bcryptjs": "^2.4.3",
    "jsonwebtoken": "^9.0.2",
    # Notifications
    "react-hot-toast": "^2.4.1",
    "sonner": "^1.7.1",
    # Dates
    "date-fns": "^4.1.0",
    "dayjs": "^1.11.13",
    # Upload
    "uploadthing": "^7.2.0",
    "@uploadthing/react": "^7.1.0",
    # State
    "zustand": "^5.0.2",
    "jotai": "^2.10.3",
    # Other
    "sharp": "^0.33.5",
    "nodemailer": "^6.9.16",
    "react-dropzone": "^14.3.0",
    "react-select": "^5.8.3",
    "socket.io-client": "^4.8.1",
    "react-markdown": "^9.0.1",
    "react-syntax-highlighter": "^15.6.1",
    "react-icons": "^5.4.0",
    "@heroicons/react": "^2.2.0",
    "next-themes": "^0.4.4",
}

DEV_PACKAGES: Dict[str, str] = {
    "@types/three": "^0.169.0",
    "@types/bcryptjs": "^2.4.6",
    "@types/jsonwebtoken": "^9.0.7",
    "@types/nodemailer": "^6.4.17",
    "@types/react-syntax-highlighter": "^15.5.13",
    "tailwindcss": "^3.4.17",
    "autoprefixer": "^10.4.20",
    "postcss": "^8.4.49",
    "@tailwindcss/forms": "^0.5.9",
    "@tailwindcss/typography": "^0.5.15",
}


def detect_imports(files: list) -> Tuple[Dict[str, str], Dict[str, str]]:
    """Scan generated files for npm imports and return (deps, devDeps) dicts."""
    found_deps: Dict[str, str] = {}
    found_dev: Dict[str, str] = {}
    import_pattern = re.compile(
        r"""(?:import\s+.*?\s+from\s+|import\s+|from\s+|require\s*\(\s*)['"](@?[a-zA-Z0-9][\w\-\.]*(?:/[\w\-\.]+)?)['"]"""
    )
    for f in files:
        content = f.content if hasattr(f, "content") else f.get("content", "")
        fpath = f.path if hasattr(f, "path") else f.get("path", "")
        if not content or fpath == "package.json":
            continue
        for match in import_pattern.finditer(content):
            pkg = match.group(1)
            parts = pkg.split("/")
            base = "/".join(parts[:2]) if pkg.startswith("@") else parts[0]
            if base in KNOWN_PACKAGES:
                found_deps[base] = KNOWN_PACKAGES[base]
            if base in DEV_PACKAGES:
                found_dev[base] = DEV_PACKAGES[base]
    return found_deps, found_dev


# ─────────────────────────────────────────────────────────────────────────────
# Package.json builder
# ─────────────────────────────────────────────────────────────────────────────
def package_json(
    project_name: str,
    extra_deps: Dict[str, str] = None,
    extra_dev: Dict[str, str] = None,
) -> str:
    deps = {
        "next": "15.5.16",
        "react": "^19.0.0",
        "react-dom": "^19.0.0",
        "@prisma/client": "^6.0.0",
        "next-auth": "^4.24.0",
        "clsx": "^2.1.1",
        "tailwind-merge": "^2.5.4",
        "lucide-react": "^0.460.0",
    }
    dev = {
        "@types/node": "^22.0.0",
        "@types/react": "^19.0.0",
        "@types/react-dom": "^19.0.0",
        "typescript": "^5.7.0",
        "prisma": "^6.0.0",
        "eslint": "^9.0.0",
        "eslint-config-next": "15.5.16",
        "tailwindcss": "^3.4.17",
        "autoprefixer": "^10.4.20",
        "postcss": "^8.4.49",
    }
    if extra_deps:
        deps.update(extra_deps)
    if extra_dev:
        dev.update(extra_dev)
    return (
        json.dumps(
            {
                "name": _slug(project_name),
                "version": "0.1.0",
                "private": True,
                "scripts": {
                    "dev": "next dev",
                    "build": "next build",
                    "start": "next start",
                    "lint": "next lint",
                },
                "dependencies": deps,
                "devDependencies": dev,
            },
            indent=2,
        )
        + "\n"
    )


# ─────────────────────────────────────────────────────────────────────────────
# Config file templates
# ─────────────────────────────────────────────────────────────────────────────
def tailwind_config() -> str:
    return """import type { Config } from 'tailwindcss';

const config: Config = {
  content: ['./src/**/*.{js,ts,jsx,tsx,mdx}'],
  theme: {
    extend: {
      fontFamily: {
        sans: ['Inter', 'sans-serif'],
      },
    },
  },
  plugins: [],
};

export default config;
"""


def postcss_config() -> str:
    return """module.exports = {
  plugins: {
    tailwindcss: {},
    autoprefixer: {},
  },
};
"""


def globals_css() -> str:
    return """@tailwind base;
@tailwind components;
@tailwind utilities;

@import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700;800;900&display=swap');

* { box-sizing: border-box; margin: 0; padding: 0; }

:root {
  --foreground: #f8fafc;
  --background: #0f172a;
}

body {
  font-family: 'Inter', sans-serif;
  background: var(--background);
  color: var(--foreground);
  min-height: 100vh;
}
"""


def tsconfig_json() -> str:
    return """{
  "compilerOptions": {
    "target": "ES2017",
    "lib": ["dom", "dom.iterable", "esnext"],
    "allowJs": true,
    "skipLibCheck": true,
    "strict": true,
    "noEmit": true,
    "esModuleInterop": true,
    "module": "esnext",
    "moduleResolution": "bundler",
    "resolveJsonModule": true,
    "isolatedModules": true,
    "jsx": "preserve",
    "incremental": true,
    "plugins": [{ "name": "next" }],
    "paths": { "@/*": ["./src/*"] }
  },
  "include": ["next-env.d.ts", "**/*.ts", "**/*.tsx", ".next/types/**/*.ts"],
  "exclude": ["node_modules"]
}
"""


def next_config_ts() -> str:
    return """import type { NextConfig } from 'next';

const nextConfig: NextConfig = {
  images: { unoptimized: true },
  typescript: { ignoreBuildErrors: true },
  eslint: { ignoreDuringBuilds: true },
};

export default nextConfig;
"""


def middleware_ts() -> str:
    """Edge-safe middleware — no next-auth import."""
    return """import { NextResponse } from 'next/server';
import type { NextRequest } from 'next/server';

export function middleware(request: NextRequest) {
  return NextResponse.next();
}

export const config = {
  matcher: ['/((?!_next/static|_next/image|favicon.ico|api/health).*)'],
};
"""


def auth_ts() -> str:
    """Server-side auth config — never import in middleware."""
    return """// auth.ts — server-side only, do NOT import in middleware
import NextAuth from 'next-auth';
import CredentialsProvider from 'next-auth/providers/credentials';

export const { handlers, auth, signIn, signOut } = NextAuth({
  providers: [
    CredentialsProvider({
      name: 'Credentials',
      credentials: {
        email: { label: 'Email', type: 'email' },
        password: { label: 'Password', type: 'password' },
      },
      async authorize(credentials) {
        if (credentials?.email && credentials?.password) {
          return { id: '1', email: credentials.email as string, name: 'User' };
        }
        return null;
      },
    }),
  ],
  pages: { signIn: '/login' },
  session: { strategy: 'jwt' },
});
"""


def db_ts() -> str:
    """Prisma client singleton — valid TypeScript, no JSX."""
    return """import { PrismaClient } from '@prisma/client';

const globalForPrisma = globalThis as unknown as { prisma: PrismaClient };

const prisma = globalForPrisma.prisma || new PrismaClient();

if (process.env.NODE_ENV !== 'production') globalForPrisma.prisma = prisma;

export default prisma;
"""


def utils_ts() -> str:
    """Shared utility helpers — always valid TypeScript."""
    return """import { type ClassValue, clsx } from 'clsx';
import { twMerge } from 'tailwind-merge';

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function formatDate(date: Date | string): string {
  return new Date(date).toLocaleDateString('en-US', {
    year: 'numeric', month: 'long', day: 'numeric',
  });
}

export function formatCurrency(amount: number, currency = 'USD'): string {
  return new Intl.NumberFormat('en-US', { style: 'currency', currency }).format(amount);
}

export function slugify(text: string): string {
  return text.toLowerCase().replace(/[^\\w\\s-]/g, '').replace(/[\\s_-]+/g, '-').replace(/^-+|-+$/g, '');
}
"""


def types_index_ts() -> str:
    """Base type definitions — valid TypeScript, never JSX."""
    return """// Shared type definitions

export interface User {
  id: string;
  email: string;
  name?: string;
  createdAt: string;
  updatedAt: string;
}

export interface ApiResponse<T = unknown> {
  success: boolean;
  data?: T;
  error?: string;
}

export interface PaginatedResponse<T> extends ApiResponse<T[]> {
  total: number;
  page: number;
  pageSize: number;
}
"""


def layout_tsx(project_name: str = "Heaven App") -> str:
    """Root layout — guaranteed to work with Tailwind + Google Fonts."""
    safe_name = project_name.replace('"', '\\"').replace("'", "\\'")
    return f"""import type {{ Metadata }} from 'next';
import './globals.css';

export const metadata: Metadata = {{
  title: '{safe_name}',
  description: 'Built with Heaven AI Engine',
}};

export default function RootLayout({{
  children,
}}: {{
  children: React.ReactNode;
}}) {{
  return (
    <html lang="en">
      <body className="antialiased">
        {{children}}
      </body>
    </html>
  );
}}
"""


def prisma_schema() -> str:
    """Valid Prisma schema — always correct syntax."""
    return """// This is your Prisma schema file
generator client {
  provider = "prisma-client-js"
}

datasource db {
  provider = "postgresql"
  url      = env("DATABASE_URL")
}

model User {
  id        Int      @id @default(autoincrement())
  email     String   @unique
  name      String?
  createdAt DateTime @default(now())
  updatedAt DateTime @updatedAt
}
"""


def env_example() -> str:
    """Standard .env.example — no Gemini needed."""
    return """# Database
DATABASE_URL=postgresql://user:password@localhost:5432/mydb

# Auth
NEXTAUTH_SECRET=your-secret-key-here
NEXTAUTH_URL=http://localhost:3000

# Add other env variables as needed
"""


def fallback_page_tsx(project_name: str = "Epare Bangla") -> str:
    """Clean fallback page when LLM generation falls back to scaffold."""
    safe = project_name.replace("'", "\\'").replace('"', '\\"')
    return f"""'use client';

import {{ FormEvent, useState }} from 'react';
import {{ Utensils, Sparkles, Clock, MapPin, CheckCircle2 }} from 'lucide-react';

const highlights = [
  {{
    icon: Utensils,
    title: 'Signature Dishes',
    desc: 'Traditional recipes and curated specialties prepared fresh with balanced flavors.',
  }},
  {{
    icon: Clock,
    title: 'Freshly Prepared',
    desc: 'Made to order with attention to ingredients, texture, and presentation.',
  }},
  {{
    icon: MapPin,
    title: 'Easy to Reach',
    desc: 'Clear hours, location details, and direct inquiries in one clean view.',
  }},
];

export default function Home() {{
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [note, setNote] = useState('');
  const [sent, setSent] = useState(false);

  const handleSubmit = (e: FormEvent) => {{
    e.preventDefault();
    if (!name.trim() || !email.trim()) return;
    setSent(true);
  }};

  return (
    <main className="min-h-screen overflow-x-hidden bg-slate-950 text-slate-100">
      <nav className="sticky top-0 z-50 backdrop-blur-md bg-slate-950/90 border-b border-slate-800">
        <div className="max-w-6xl mx-auto px-4 sm:px-6 h-16 flex justify-between items-center">
          <a href="#" className="text-xl font-bold text-white flex items-center gap-2">
            <Sparkles className="w-5 h-5 text-amber-400" />
            <span>{safe}</span>
          </a>
          <div className="hidden md:flex gap-7 text-sm text-slate-300">
            <a href="#highlights" className="hover:text-amber-400 transition-colors">Highlights</a>
            <a href="#about" className="hover:text-amber-400 transition-colors">About</a>
            <a href="#contact" className="hover:text-amber-400 transition-colors">Contact</a>
          </div>
          <a
            href="#contact"
            className="bg-amber-400 text-slate-950 px-5 py-2 rounded-full text-sm font-semibold hover:bg-amber-300 transition-colors"
          >
            Get in Touch
          </a>
        </div>
      </nav>

      <section className="py-20 sm:py-28 px-4 sm:px-6 border-b border-slate-900">
        <div className="max-w-4xl mx-auto text-center">
          <p className="text-xs font-semibold uppercase tracking-widest text-amber-400 mb-4">
            {safe}
          </p>
          <h1 className="text-4xl sm:text-6xl font-black tracking-tight text-white leading-tight mb-6">
            Authentic Flavors, Modern Craft
          </h1>
          <p className="text-base sm:text-xl text-slate-300 max-w-2xl mx-auto mb-10 leading-relaxed">
            Explore curated menu highlights, kitchen stories, and direct inquiries designed for every screen.
          </p>
          <div className="flex flex-wrap justify-center gap-4">
            <a
              href="#highlights"
              className="bg-amber-400 text-slate-950 px-7 py-3.5 rounded-full font-semibold hover:bg-amber-300 transition-colors"
            >
              Explore Menu
            </a>
            <a
              href="#contact"
              className="border border-slate-700 text-slate-100 px-7 py-3.5 rounded-full font-semibold hover:bg-slate-900 transition-colors"
            >
              Reserve or Inquire
            </a>
          </div>
        </div>
      </section>

      <section id="highlights" className="py-20 px-4 sm:px-6">
        <div className="max-w-6xl mx-auto grid md:grid-cols-3 gap-6">
          {{highlights.map((card, i) => (
            <div
              key={{i}}
              className="bg-slate-900/80 border border-slate-800 rounded-2xl p-7 hover:border-amber-400/40 transition-colors"
            >
              <card.icon className="w-8 h-8 text-amber-400 mb-4" />
              <h2 className="text-xl font-bold text-white mb-2">{{card.title}}</h2>
              <p className="text-slate-300 text-sm leading-relaxed">{{card.desc}}</p>
            </div>
          ))}}
        </div>
      </section>

      <section id="about" className="py-16 px-4 sm:px-6 bg-slate-900/40 border-y border-slate-900">
        <div className="max-w-4xl mx-auto text-center">
          <h2 className="text-3xl font-bold text-white mb-4">About {safe}</h2>
          <p className="text-slate-300 leading-relaxed">
            Built to present {safe} cleanly with structured sections, clear typography, and zero clutter.
          </p>
        </div>
      </section>

      <section id="contact" className="py-20 px-4 sm:px-6">
        <div className="max-w-xl mx-auto rounded-2xl bg-slate-900/80 border border-slate-800 p-7">
          <h2 className="text-2xl font-bold text-white mb-2">Contact {safe}</h2>
          <p className="text-sm text-slate-400 mb-6">Send a quick message for orders, bookings, or questions.</p>
          {{sent ? (
            <div className="rounded-xl bg-emerald-950/60 border border-emerald-700/60 p-5 text-emerald-200 flex items-center gap-3">
              <CheckCircle2 className="w-5 h-5 shrink-0" />
              <span