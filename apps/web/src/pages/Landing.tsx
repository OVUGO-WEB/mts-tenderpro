import { Link } from 'react-router-dom'
import { CheckCircle, ArrowRight, Shield, Zap, Globe, Phone } from 'lucide-react'

export default function LandingPage() {
  return (
    <div className="min-h-screen bg-white">
      {/* Hero */}
      <header className="relative overflow-hidden">
        <div className="absolute inset-0 bg-gradient-to-br from-navy-900 via-navy-800 to-navy-700" />
        <div className="relative max-w-6xl mx-auto px-6 py-24 md:py-32">
          <div className="max-w-3xl">
            <div className="inline-flex items-center gap-2 bg-white/10 backdrop-blur-sm rounded-full px-4 py-1.5 text-sm text-white/90 mb-6">
              <Globe size={14} />
              <span>Namibia Only • Africa/Windhoek • NAD</span>
            </div>
            <h1 className="text-4xl md:text-6xl font-bold text-white leading-tight tracking-tight">
              TenderPro AI
              <span className="block text-blue-300 mt-2">Private Tender Intelligence</span>
            </h1>
            <p className="mt-6 text-lg md:text-xl text-white/80 leading-relaxed max-w-2xl">
              One powerful platform. Source-grounded extraction, compliance tracking, pricing intelligence, and bid management — purpose-built for Namibia's procurement landscape.
            </p>
            <div className="mt-10 flex flex-wrap gap-4">
              <Link to="/signup" className="inline-flex items-center gap-2 bg-white text-navy-900 font-semibold rounded-2xl px-8 py-3.5 text-base hover:bg-blue-50 transition-colors shadow-lg">
                Get Started <ArrowRight size={18} />
              </Link>
              <a href="tel:+264816928097" className="inline-flex items-center gap-2 border-2 border-white/30 text-white font-semibold rounded-2xl px-8 py-3.5 text-base hover:bg-white/10 transition-colors">
                <Phone size={18} /> +264 81 692 8097
              </a>
            </div>
          </div>
        </div>
      </header>

      {/* Social Proof */}
      <section className="border-b border-slate-100 bg-slate-50/50">
        <div className="max-w-6xl mx-auto px-6 py-8">
          <p className="text-center text-sm text-slate-500 mb-4">Trusted by procurement teams across Namibia</p>
          <div className="flex flex-wrap justify-center gap-8 text-slate-400 text-sm font-medium">
            <span>Windhoek</span><span>•</span><span>Walvis Bay</span><span>•</span><span>Oshakati</span><span>•</span><span>Swakopmund</span><span>•</span><span>Rundu</span>
          </div>
        </div>
      </section>

      {/* Why TenderPro */}
      <section className="max-w-6xl mx-auto px-6 py-20 md:py-28">
        <div className="text-center max-w-2xl mx-auto mb-16">
          <h2 className="text-3xl md:text-4xl font-bold text-slate-900 tracking-tight">Built for serious procurement teams</h2>
          <p className="mt-4 text-lg text-slate-600">No tiers. No trials. One complete platform.</p>
        </div>
        <div className="grid md:grid-cols-3 gap-8">
          {[
            { icon: <Shield size={24} />, title: "Source-Grounded", desc: "Every extraction traces to a document, page, and field. Never guesses prices or dates." },
            { icon: <Zap size={24} />, title: "Auto-Pilot Pipeline", desc: "Upload a tender and the system extracts BoQ, matches suppliers, searches prices, and generates a draft report." },
            { icon: <Globe size={24} />, title: "Namibia-First", desc: "Built for NAD, Africa/Windhoek time, BIPA, SSC, and Namibian procurement rules." },
          ].map((f, i) => (
            <div key={i} className="bg-white rounded-2xl border border-slate-200 p-8 shadow-sm hover:shadow-md transition-shadow">
              <div className="w-12 h-12 rounded-xl bg-navy-50 text-navy-700 grid place-items-center mb-5">{f.icon}</div>
              <h3 className="text-lg font-semibold text-slate-900">{f.title}</h3>
              <p className="mt-2 text-slate-600 leading-relaxed">{f.desc}</p>
            </div>
          ))}
        </div>
      </section>

      {/* What's Included */}
      <section className="bg-slate-50 border-y border-slate-100">
        <div className="max-w-6xl mx-auto px-6 py-20 md:py-28">
          <div className="text-center max-w-2xl mx-auto mb-16">
            <h2 className="text-3xl md:text-4xl font-bold text-slate-900 tracking-tight">Everything you need</h2>
            <p className="mt-4 text-lg text-slate-600">No modules to bolt on. It's all included.</p>
          </div>
          <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-4">
            {[
              "Document upload with OCR pipeline",
              "Compliance matrix (7+ Namibian requirements)",
              "BOQ pricing workspace with landed cost",
              "Bid/No-Bid decision engine",
              "Risk assessment (4 dimensions)",
              "RFQ generator with Excel templates",
              "Supplier directory + match scoring",
              "Price memory with verdict system",
              "Addendum version intelligence",
              "Discovery from 12 Namibian portals",
              "AI assistant with evidence citations",
              "Full audit trail + RBAC",
            ].map((item, i) => (
              <div key={i} className="flex items-start gap-3 bg-white rounded-xl border border-slate-200 p-4">
                <CheckCircle size={18} className="text-emerald-600 mt-0.5 shrink-0" />
                <span className="text-sm text-slate-700 font-medium">{item}</span>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Pricing */}
      <section className="max-w-6xl mx-auto px-6 py-20 md:py-28">
        <div className="max-w-xl mx-auto">
          <div className="bg-gradient-to-br from-navy-900 to-navy-700 rounded-3xl p-10 md:p-12 text-white shadow-2xl">
            <h2 className="text-2xl md:text-3xl font-bold tracking-tight">One plan. One price.</h2>
            <p className="mt-3 text-white/70">No small packages. No hidden fees.</p>
            <div className="mt-8 space-y-4">
              <div className="flex justify-between items-baseline border-b border-white/10 pb-4">
                <span className="text-white/80">Onboarding</span>
                <span className="text-2xl font-bold">NAD 250,000 <span className="text-sm font-normal text-white/60">once-off</span></span>
              </div>
              <div className="flex justify-between items-baseline border-b border-white/10 pb-4">
                <span className="text-white/80">Subscription</span>
                <span className="text-2xl font-bold">NAD 2,500 <span className="text-sm font-normal text-white/60">/month</span></span>
              </div>
              <div className="flex justify-between items-baseline">
                <span className="text-white/80">VAT</span>
                <span className="text-base">15% (added to invoices)</span>
              </div>
            </div>
            <div className="mt-8 space-y-3">
              <Link to="/signup" className="block w-full text-center bg-white text-navy-900 font-semibold rounded-2xl py-3.5 hover:bg-blue-50 transition-colors">
                Get Started
              </Link>
              <a href="tel:+264816928097" className="block w-full text-center border-2 border-white/30 font-semibold rounded-2xl py-3.5 hover:bg-white/10 transition-colors">
                Call +264 81 692 8097
              </a>
            </div>
            <p className="mt-6 text-xs text-white/50 text-center">Pay by EFT. Access activates on payment confirmation.</p>
          </div>
        </div>
      </section>

      {/* FAQ */}
      <section className="bg-slate-50 border-t border-slate-100">
        <div className="max-w-3xl mx-auto px-6 py-20">
          <h2 className="text-2xl font-bold text-slate-900 text-center mb-10">Frequently asked questions</h2>
          <div className="space-y-6">
            {[
              { q: "How do I pay?", a: "EFT to our bank account. Upload proof of payment at checkout. Your account activates once confirmed." },
              { q: "When do I get access?", a: "As soon as your onboarding payment is confirmed. Typically within 2 business days." },
              { q: "Do you offer trials?", a: "No. We onboard only committed teams. Our pricing reflects the value we deliver." },
              { q: "Can I cancel?", a: "Yes. Cancel anytime with 30 days' notice. No penalties." },
              { q: "Is my data secure?", a: "Yes. Private instance, encrypted banking, RBAC, full audit trail. Namibia-only hosting." },
            ].map((faq, i) => (
              <div key={i} className="bg-white rounded-xl border border-slate-200 p-6">
                <h3 className="font-semibold text-slate-900">{faq.q}</h3>
                <p className="mt-2 text-slate-600 text-sm leading-relaxed">{faq.a}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Footer */}
      <footer className="border-t border-slate-200 bg-white">
        <div className="max-w-6xl mx-auto px-6 py-12">
          <div className="flex flex-wrap justify-between gap-8">
            <div>
              <div className="font-bold text-navy-900 text-lg">TenderPro AI</div>
              <p className="mt-2 text-sm text-slate-500 max-w-xs">Private tender intelligence for Namibia. Source-grounded, audit-ready, deterministic.</p>
            </div>
            <div className="flex gap-12">
              <div>
                <h4 className="text-sm font-semibold text-slate-900 mb-3">Product</h4>
                <div className="space-y-2 text-sm text-slate-600">
                  <Link to="/signup" className="block hover:text-navy-700">Sign Up</Link>
                  <a href="tel:+264816928097" className="block hover:text-navy-700">Contact</a>
                </div>
              </div>
              <div>
                <h4 className="text-sm font-semibold text-slate-900 mb-3">Legal</h4>
                <div className="space-y-2 text-sm text-slate-600">
                  <span>Terms & Conditions</span>
                  <span>Privacy Policy</span>
                </div>
              </div>
            </div>
          </div>
          <div className="mt-8 pt-8 border-t border-slate-100 text-center text-sm text-slate-400">
            © 2026 TenderPro AI. All rights reserved. Namibia.
          </div>
        </div>
      </footer>
    </div>
  )
}
