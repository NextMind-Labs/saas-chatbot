import type { Landing } from "@/lib/landing";
import { site } from "@/lib/site";
import { ConnectTabs } from "./connect-tabs";
import { HeroDemo } from "./hero-demo";
import { LearningLoop } from "./learning-loop";
import { Logo } from "./logo";
import { SiteWidget } from "./site-widget";
import { ThemeToggle } from "./theme";
import { Tour } from "./tour";

/** Circuit lines behind the first screen, with light travelling along them. */
function Circuit() {
  const lines = ["M-20 120H220L330 230H560", "M1460 90H1180L1040 230V420", "M-20 560H160L300 420V300", "M1460 520H1240L1120 640H860", "M620 -20V90L740 210H900"];
  return (
    <svg className="circuit" viewBox="0 0 1440 720" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
      {lines.map(d => <path key={d} d={d} />)}
      {lines.map((d, i) => <path key={`p${d}`} d={d} className={`pulse p${i}`} pathLength={100} />)}
      {[[560, 230], [1040, 420], [300, 300], [860, 640], [900, 210]].map(([x, y]) => <circle key={x} cx={x} cy={y} r="7" />)}
    </svg>
  );
}

export function LandingPage({ t }: { t: Landing }) {
  const links = t.nav.map(([href, label]) => <a key={href} href={href}>{label}</a>);
  return (
    <>
      <header className="top">
        <div className="wrap">
          <a href={t.lang === "ar" ? "/" : "/en/"} aria-label={site.product[t.lang]}><Logo lang={t.lang} /></a>
          <nav aria-label={t.menu}>{links}</nav>
          <div className="top-end">
            <a className="quiet" href={t.other.href} lang={t.lang === "ar" ? "en" : "ar"}>{t.other.label}</a>
            <ThemeToggle label={t.theme} />
            <a className="btn" href="/login/">{t.login}</a>
            <details className="menu"><summary aria-label={t.open}><i /></summary><nav aria-label={t.menu}>{links}</nav></details>
          </div>
        </div>
      </header>

      <main>
        <div className="stage">
          <Circuit />
          <section className="hero wrap">
            <div className="hero-text">
              <p className="product">{t.product}</p>
              <h1><span>{t.title[0]}</span> <em>{t.title[1]}</em></h1>
              <p className="lead">{t.lead}</p>
              <div className="row">
                <a className="btn primary big" href={t.ctaLink}>{t.cta}</a>
                <a className="btn big" href="#how">{t.second}</a>
              </div>
            </div>
            <HeroDemo demo={t.demo} rtl={t.lang === "ar"} />
          </section>
        </div>

        <section id="how" className="wrap section">
          <h2>{t.howTitle}</h2>
          <ol className="steps">
            {t.how.map(([title, text]) => <li key={title}><i /><h3>{title}</h3><p>{text}</p></li>)}
          </ol>
        </section>

        <section className="wrap section split rise">
          <div>
            <h2>{t.loop.title}</h2>
            <p className="lead">{t.loop.text}</p>
          </div>
          <div>
            <LearningLoop t={t.loop} />
            <p className="loop-after">{t.loop.after}</p>
          </div>
        </section>

        <section id="tour" className="wrap section rise">
          <h2>{t.tour.title}</h2>
          <Tour t={t.tour} />
        </section>

        <section id="connect" className="wrap section rise">
          <h2>{t.connectTitle}</h2>
          <p className="lead">{t.connectText}</p>
          <ConnectTabs t={t} />
        </section>

        <section id="privacy" className="band">
          <div className="wrap rise">
            <div>
              <h2>{t.privacyTitle}</h2>
              <p className="lead">{t.privacyText}</p>
            </div>
            <dl>{t.privacy.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>
          </div>
        </section>

        <section id="plans" className="wrap section plain rise">
          <h2>{t.plansTitle}</h2>
          <p className="lead">{t.plansText}</p>
          <div className="plans">
            {t.plans.map(p => (
              <article key={p.t} className="card">
                <p className="muted small">{p.for}</p>
                <h3>{p.t}</h3>
                <p>{p.d}</p>
                <ul>{p.list.map(x => <li key={x}>{x}</li>)}</ul>
                <a className="btn" href={t.ctaLink}>{t.plansCta}</a>
              </article>
            ))}
          </div>
        </section>

        <section id="faq" className="wrap section split rise">
          <h2>{t.faqTitle}</h2>
          <div className="faq">
            {t.faq.map(([q, a], i) => <details key={q} open={i === 0}><summary>{q}</summary><p>{a}</p></details>)}
          </div>
        </section>

        <section className="wrap end rise">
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
