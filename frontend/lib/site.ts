/** Names and contact details, in one place. */
export const site = {
  product: { ar: "ساعدني", en: "Saedni" },
  company: "NextMind.ai",
  companyUrl: "https://nextmindai.net",
  whatsapp: "201098958271",
  phone: "01098958271",
  email: "customersupport@nextmindai.net",
};

export const whatsappLink = (text: string) =>
  `https://wa.me/${site.whatsapp}?text=${encodeURIComponent(text)}`;
