/** Emoji + gradient "photo" for a dish, so menus feel visual without image files. */
const RULES: [RegExp, string][] = [
  [/biryani|pulao|fried rice|rice/i, "\u{1F35B}"],
  [/dosa|uttapam|idli|vada|appam/i, "\u{1F95E}"],
  [/paneer|tikka|kebab|tandoor/i, "\u{1F9C0}"],
  [/chicken|butter chicken|kung pao|chettinad/i, "\u{1F357}"],
  [/mutton|rogan|keema|lamb/i, "\u{1F356}"],
  [/prawn|fish|crab|seafood/i, "\u{1F364}"],
  [/pizza/i, "\u{1F355}"],
  [/burger/i, "\u{1F354}"],
  [/noodle|chow|hakka|ramen|pasta/i, "\u{1F35C}"],
  [/momo|dumpling/i, "\u{1F95F}"],
  [/roll|wrap|kathi|shawarma/i, "\u{1F32F}"],
  [/sandwich|toast/i, "\u{1F96A}"],
  [/ice cream|kulfi|gelato/i, "\u{1F368}"],
  [/cake|brownie|pastry|gulab|jalebi|halwa|kheer|dessert|rasmalai|sweet/i, "\u{1F370}"],
  [/coffee|chai|tea|lassi|shake|juice/i, "\u2615"],
  [/thali|meal|combo/i, "\u{1F371}"],
  [/soup/i, "\u{1F963}"],
  [/salad|bowl|sprout/i, "\u{1F957}"],
  [/dal|curry|masala|sabzi|pav bhaji|chole|rajma|kadai|korma|makhani/i, "\u{1F372}"],
  [/samosa|pakora|chaat|bhel|puri|snack/i, "\u{1F960}"],
];

const GRADIENTS = [
  ["#ff9a44", "#ff4d6d"],
  ["#f9d423", "#ff7a2f"],
  ["#43e97b", "#2bb673"],
  ["#4facfe", "#7a5cff"],
  ["#f093fb", "#f5576c"],
  ["#fa709a", "#fee140"],
];

export function dishArt(name: string): { emoji: string; gradient: string } {
  const emoji = RULES.find(([re]) => re.test(name))?.[1] ?? "\u{1F37D}\uFE0F";
  let h = 0;
  for (const ch of name) h = (h * 31 + ch.charCodeAt(0)) >>> 0;
  const [a, b] = GRADIENTS[h % GRADIENTS.length];
  return { emoji, gradient: `linear-gradient(135deg, ${a}, ${b})` };
}