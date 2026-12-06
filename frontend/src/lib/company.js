// Business types: they decide which tabs a company sees.
export const BUSINESS_TYPES = [
  { id: "restaurant", label: "Restaurant or café", hint: "Google and delivery app reviews", reviews: true },
  { id: "retail", label: "Shop", hint: "Supermarket, electronics, beauty and more", reviews: true },
  { id: "clothing", label: "Clothing and fashion", hint: "Boutiques, shoes, jewellery", reviews: true },
  { id: "hotel", label: "Hotel", hint: "Google and booking site reviews", reviews: true },
  { id: "services", label: "Salon, clinic or services", hint: "Appointments and walk-ins", reviews: true },
  { id: "private", label: "Private company", hint: "No public reviews: sales only", reviews: false },
];

export const hasReviews = (company) => (company?.business_type || "") !== "private";
export const typeLabel = (id) => BUSINESS_TYPES.find((t) => t.id === id)?.label || "";
