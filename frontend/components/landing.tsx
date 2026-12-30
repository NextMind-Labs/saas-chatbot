import type { Landing } from "@/lib/landing";
import { site } from "@/lib/site";
import { ConnectTabs } from "./connect-tabs";
import { HeroDemo } from "./hero-demo";
import { Logo } from "./logo";
import { SiteWidget } from "./site-widget";
import { ThemeToggle } from "./theme";

export function LandingPage({ t }: { t: Landing }) {
  return (
    <>
      <header className="top">
        <div className="wrap">
          <a href={t.lang === "ar" ? "/" : "/en/"} aria-label={site.product[t.lang]}><Logo lang={t.lang} /></a>
          <nav aria-label={t.menu}>{t.nav.map(([href, label]) => <a key={href} href={href}>{label}</a>)}</nav>
          <div className="top-end">
            <a className="quiet" href={t.other.href} lang={t.lang === "ar" ? "en" : "ar"}>{t.other.label}</a>
            <ThemeToggle label={t.theme} />
            <a className="btn" href="/login/">{t.login}</a>
          </div>
        </div>
      </header>

      <main>
        <section className="hero wrap">
          <div>
            <p className="product">{t.product}</p>
            <h1>{t.title[0]}<br /><em>{t.title[1]}</em></h1>
            <p className="lead">{t.lead}</p>
            <div className="row">
              <a className="btn primary big" href={t.ctaLink}>{t.cta}</a>
              <a className="btn big" href="#how">{t.second}</a>
            </div>
          </div>
          <HeroDemo demo={t.demo} rtl={t.lang === "ar"} />
        </section>

        <section id="how" className="wrap section">
          <h2>{t.howTitle}</h2>
          <ol className="steps">
            {t.how.map(([title, text]) => <li key={title}><i /><h3>{title}</h3><p>{text}</p></li>)}
          </ol>
        </section>

        <section className="wrap section split">
          <div>
            <h2>{t.gapsTitle}</h2>
            <p className="lead">{t.gapsText}</p>
          </div>
          <div className="card gaps">
            <h3>{t.gapsList}</h3>
            <ul>{t.gaps.map(q => <li key={q}>{q}</li>)}</ul>
          </div>
        </section>

        <section id="connect" className="wrap section">
          <h2>{t.connectTitle}</h2>
          <p className="lead">{t.connectText}</p>
          <ConnectTabs t={t} />
        </section>

        <section id="privacy" className="band">
          <div className="wrap">
            <div>
              <h2>{t.privacyTitle}</h2>
              <p className="lead">{t.privacyText}</p>
            </div>
            <dl>{t.privacy.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>
          </div>
        </section>

        <section id="faq" className="wrap section split">
          <h2>{t.faqTitle}</h2>
          <div className="faq">
            {t.faq.map(([q, a], i) => <details key={q} open={i === 0}><summary>{q}</summary><p>{a}</p></details>)}
          </div>
        </section>

        <section className="wrap end">
          <h2>{t.endTitle}</h2>
          <p className="lead">{t.endText}</p>
          <a className="btn primary big" href={t.ctaLink}>{t.cta}</a>
        </section>
      </main>

      <footer className="foot">
        <div className="wrap">
          <div><Logo lang={t.lang} /><p className="muted">{t.by}</p></div>
          <ul>
            <li><a href={site.companyUrl}>{t.company}</a></li>
            <li><a href={`tel:+${site.whatsapp}`} dir="ltr">{site.phone}</a></li>
            <li><a href={`mailto:${site.email}`} dir="ltr">{site.email}</a></li>
          </ul>
        </div>
      </footer>
      <SiteWidget lang={t.lang} />
    </>
  );
}
