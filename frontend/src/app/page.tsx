import Link from "next/link";

const DEMO = [
  ["Customer", "customer@example.com", "Customer@123"],
  ["Vendor", "freshmart@example.com", "Vendor@123"],
  ["Admin", "admin@example.com", "Admin@123"],
];

export default function Home() {
  return (
    <div className="space-y-10 py-6">
      <section className="space-y-3 text-center">
        <h1 className="text-3xl font-bold tracking-tight text-slate-900 sm:text-4xl">
          Find the cheapest groceries, delivered in minutes
        </h1>
        <p className="mx-auto max-w-2xl text-slate-600">
          Compare live prices, discounts, stock and delivery times across Blinkit, Zepto and Swiggy Instamart, or
          shop directly from local vendors on our marketplace.
        </p>
      </section>

      <section className="grid gap-4 md:grid-cols-2">
        <Link href="/compare" className="group rounded-2xl border border-slate-200 bg-white p-6 shadow-sm transition hover:border-emerald-300 hover:shadow-md">
          <p className="text-sm font-medium text-emerald-700">Price comparison</p>
          <h2 className="mt-1 text-xl font-semibold text-slate-900">Compare quick-commerce prices</h2>
          <p className="mt-2 text-sm text-slate-600">
            Search &quot;amul milk&quot; and see every platform side by side, with the lowest in-stock price highlighted.
          </p>
          <span className="mt-4 inline-block text-sm font-medium text-emerald-700 group-hover:underline">Start comparing →</span>
        </Link>
        <Link href="/shop" className="group rounded-2xl border border-slate-200 bg-white p-6 shadow-sm transition hover:border-emerald-300 hover:shadow-md">
          <p className="text-sm font-medium text-sky-700">Multi-vendor marketplace</p>
          <h2 className="mt-1 text-xl font-semibold text-slate-900">Shop from local vendors</h2>
          <p className="mt-2 text-sm text-slate-600">
            One cart, many sellers: your order is split per vendor automatically, and each vendor ships their part.
          </p>
          <span className="mt-4 inline-block text-sm font-medium text-sky-700 group-hover:underline">Browse products →</span>
        </Link>
      </section>

      <section className="rounded-2xl border border-slate-200 bg-white p-6">
        <h3 className="font-semibold text-slate-900">Demo accounts</h3>
        <div className="mt-3 overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="text-xs uppercase text-slate-500">
              <tr><th className="py-1 pr-4">Role</th><th className="py-1 pr-4">Email</th><th className="py-1">Password</th></tr>
            </thead>
            <tbody className="font-mono text-slate-700">
              {DEMO.map(([role, email, pw]) => (
                <tr key={email} className="border-t border-slate-100">
                  <td className="py-1.5 pr-4 font-sans">{role}</td>
                  <td className="py-1.5 pr-4">{email}</td>
                  <td className="py-1.5">{pw}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
