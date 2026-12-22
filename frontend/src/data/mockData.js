export const NAV_ITEMS = [
  { id: 'dashboard', label: 'Dashboard', icon: 'dashboard' },
  { id: 'profile', label: 'My Profile', icon: 'user' },
  { id: 'allergies', label: 'My Allergies', icon: 'shieldAlert' },
  { id: 'catalogue', label: 'Food Catalogue', icon: 'utensils' },
  { id: 'plans', label: 'Nutrition Plans', icon: 'calendar' },
  { id: 'review', label: 'Professional Review', icon: 'clipboardCheck' },
  { id: 'settings', label: 'Settings', icon: 'settings' },
]

export const USER_PROFILE = {
  name: 'Maya Patel',
  initials: 'MP',
  role: 'Patient Member',
  email: 'maya.patel@example.com',
  age: 29,
  height: '165 cm',
  weight: '61 kg',
  dietaryPreference: 'Mediterranean-style, Low Sodium',
  primaryGoal: 'Balanced weight maintenance & safe allergen avoidance',
  dailyCalorieGoal: 1950,
  assignedDietitian: 'Dr. Hannah Brooks, RD',
  lastCheckIn: '14 Dec 2026',
  emergencyContact: 'Rohan Patel · +44 7700 900412',
}

export const SUMMARY_CARDS = [
  {
    id: 'safe-foods',
    label: 'Safe Foods Verified',
    value: '142',
    trend: '+8 added this month',
    trendType: 'positive',
    icon: 'leaf',
    accent: 'green',
  },
  {
    id: 'active-allergies',
    label: 'Active Allergies',
    value: '3',
    trend: '2 severe · 1 moderate',
    trendType: 'alert',
    icon: 'shieldAlert',
    accent: 'red',
  },
  {
    id: 'daily-target',
    label: 'Daily Calorie Target',
    value: '1,950',
    trend: '1,480 kcal logged today',
    trendType: 'neutral',
    icon: 'flame',
    accent: 'sage',
  },
  {
    id: 'pending-reviews',
    label: 'Plans Awaiting Review',
    value: '2',
    trend: 'Next review: 20 Dec',
    trendType: 'pending',
    icon: 'clipboardCheck',
    accent: 'amber',
  },
]

export const ALLERGY_WARNINGS = [
  {
    id: 'warn-1',
    allergen: 'Peanuts',
    severity: 'Severe',
    title: 'Cross-contamination notice on Asian Noodle Bowl',
    description:
      'The proposed Friday dinner recipe uses sesame oil bottled in a facility that also processes peanuts. Substitute with cold-pressed olive oil or verified peanut-free toasted sesame oil.',
    relatedPlan: 'Weekday Balance Plan (Week 51)',
    updatedAt: 'Today, 09:40',
    actionLabel: 'Review Recipe Note',
  },
  {
    id: 'warn-2',
    allergen: 'Shellfish',
    severity: 'Severe',
    title: 'Hidden ingredient check: Caesar-style dressing',
    description:
      'Flagged store-bought dressing contains anchovy paste; although finfish is tolerated, confirm kitchen preparation avoids shared shellfish surfaces.',
    relatedPlan: 'Heart-Healthy Lunch Series',
    updatedAt: 'Yesterday, 16:15',
    actionLabel: 'View Ingredient List',
  },
  {
    id: 'warn-3',
    allergen: 'Lactose / Dairy',
    severity: 'Moderate',
    title: 'Dairy swap recommended for breakfast parfait',
    description:
      'Standard Greek yogurt listed in Tuesday breakfast may cause mild discomfort. Recommended swap: unsweetened almond or soy yogurt fortified with calcium.',
    relatedPlan: 'Morning Energy Starter',
    updatedAt: '15 Dec 2026',
    actionLabel: 'Check Substitute',
  },
]

export const ALLERGY_PROFILE = [
  {
    id: 'alg-1',
    name: 'Peanuts',
    category: 'Legume / Nut',
    severity: 'Severe',
    reaction: 'Hives, throat tightness (EpiPen carried)',
    diagnosed: '2018',
    avoidNotes: 'Strict avoidance including cold-pressed peanut oil and shared bakery lines.',
  },
  {
    id: 'alg-2',
    name: 'Shellfish',
    category: 'Seafood',
    severity: 'Severe',
    reaction: 'Facial swelling and respiratory discomfort',
    diagnosed: '2020',
    avoidNotes: 'Avoid prawns, crab, lobster, mussels, and crustacean-based broths.',
  },
  {
    id: 'alg-3',
    name: 'Dairy (Lactose)',
    category: 'Milk & Dairy',
    severity: 'Moderate',
    reaction: 'Digestive bloating and cramps within 2 hours',
    diagnosed: '2023',
    avoidNotes: 'Limit milk, soft cheeses, and cream; lactose-free fortified alternatives approved.',
  },
]

export const NUTRITION_OVERVIEW = {
  caloriesConsumed: 1480,
  caloriesGoal: 1950,
  hydrationLiters: 1.9,
  hydrationGoal: 2.4,
  macros: [
    { id: 'protein', label: 'Protein', current: 86, goal: 110, unit: 'g', color: '#2e7d5b' },
    { id: 'carbs', label: 'Carbohydrates', current: 162, goal: 220, unit: 'g', color: '#58a482' },
    { id: 'fat', label: 'Healthy Fats', current: 49, goal: 65, unit: 'g', color: '#8ac5a6' },
    { id: 'fiber', label: 'Dietary Fiber', current: 24, goal: 30, unit: 'g', color: '#3b8b96' },
  ],
  micronutrients: [
    { label: 'Calcium', percent: 84, amount: '840 / 1,000 mg' },
    { label: 'Iron', percent: 76, amount: '13.7 / 18 mg' },
    { label: 'Vitamin D', percent: 68, amount: '10.2 / 15 mcg' },
    { label: 'Sodium', percent: 61, amount: '1,220 / 2,000 mg' },
  ],
  weeklyIntake: [
    { day: 'Mon', calories: 1890, goal: 1950 },
    { day: 'Tue', calories: 1940, goal: 1950 },
    { day: 'Wed', calories: 1780, goal: 1950 },
    { day: 'Thu', calories: 1965, goal: 1950 },
    { day: 'Fri', calories: 1840, goal: 1950 },
    { day: 'Sat', calories: 2010, goal: 1950 },
    { day: 'Sun', calories: 1480, goal: 1950 },
  ],
}

export const RECENT_MEAL_PLANS = [
  {
    id: 'plan-101',
    name: 'Weekday Balance Plan (Week 51)',
    period: '14 Dec – 20 Dec 2026',
    mealsCount: 21,
    avgCalories: 1920,
    allergenStatus: 'Warning Flagged',
    allergenType: 'warn',
    reviewer: 'Dr. Hannah Brooks, RD',
    reviewStatus: 'Pending Review',
    updated: '18 Dec 2026',
    reviewerNote:
      'Overall macronutrient balance is solid. Please swap Friday dinner sesame oil for a verified peanut-free bottle before final sign-off.',
    sampleMeals: [
      { meal: 'Breakfast', item: 'Rolled oats with chia seeds, berries & calcium-fortified oat milk' },
      { meal: 'Lunch', item: 'Grilled herb chicken quinoa bowl with cucumber & lemon vinaigrette' },
      { meal: 'Dinner', item: 'Baked salmon, roasted sweet potato & steamed broccoli' },
    ],
  },
  {
    id: 'plan-102',
    name: 'Mediterranean Anti-Inflammatory',
    period: '07 Dec – 13 Dec 2026',
    mealsCount: 21,
    avgCalories: 1955,
    allergenStatus: 'Allergen Clear',
    allergenType: 'safe',
    reviewer: 'Dr. Hannah Brooks, RD',
    reviewStatus: 'Approved',
    updated: '06 Dec 2026',
    reviewerNote:
      'No peanut, shellfish, or lactose ingredients detected. Good fiber intake (31 g/day average) and consistent hydration notes.',
    sampleMeals: [
      { meal: 'Breakfast', item: 'Whole-grain toast with smashed avocado, poached egg & tomato' },
      { meal: 'Lunch', item: 'Lentil & roasted pepper salad with olive oil dressing' },
      { meal: 'Dinner', item: 'Lemon garlic cod with wild rice & sautéed spinach' },
    ],
  },
  {
    id: 'plan-103',
    name: 'Morning Energy Starter',
    period: '01 Dec – 07 Dec 2026',
    mealsCount: 7,
    avgCalories: 460,
    allergenStatus: 'Dairy Swap Needed',
    allergenType: 'danger',
    reviewer: 'Samuel Ortiz, RD',
    reviewStatus: 'Needs Revision',
    updated: '02 Dec 2026',
    reviewerNote:
      'Tuesday and Thursday entries still list regular Greek yogurt. Replace with unsweetened fortified soy or almond yogurt and resubmit.',
    sampleMeals: [
      { meal: 'Option A', item: 'Lactose-free yogurt bowl with pumpkin seeds & sliced pear' },
      { meal: 'Option B', item: 'Spinach, banana & oat protein smoothie with almond milk' },
      { meal: 'Option C', item: 'Buckwheat pancakes with warm blueberry compote' },
    ],
  },
  {
    id: 'plan-104',
    name: 'High-Fiber Plant-Forward Week',
    period: '23 Nov – 29 Nov 2026',
    mealsCount: 21,
    avgCalories: 1885,
    allergenStatus: 'Allergen Clear',
    allergenType: 'safe',
    reviewer: 'Dr. Hannah Brooks, RD',
    reviewStatus: 'Approved',
    updated: '22 Nov 2026',
    reviewerNote:
      'Well-diversified legumes and leafy greens. Iron intake met daily targets when paired with vitamin C-rich citrus dressings.',
    sampleMeals: [
      { meal: 'Breakfast', item: 'Overnight oats with flaxseed, apple & cinnamon' },
      { meal: 'Lunch', item: 'Chickpea & roasted zucchini wrap with tahini-lemon drizzle' },
      { meal: 'Dinner', item: 'Tofu & mixed vegetable stir-fry over brown jasmine rice' },
    ],
  },
  {
    id: 'plan-105',
    name: 'Heart-Healthy Lunch Series',
    period: '16 Nov – 22 Nov 2026',
    mealsCount: 10,
    avgCalories: 590,
    allergenStatus: 'Label Check Pending',
    allergenType: 'warn',
    reviewer: 'Samuel Ortiz, RD',
    reviewStatus: 'Pending Review',
    updated: '17 Nov 2026',
    reviewerNote:
      'Awaiting confirmation of store-bought dressing label for cross-contamination statement on shared seafood processing lines.',
    sampleMeals: [
      { meal: 'Day 1', item: 'Turkey, avocado & arugula whole-grain pita' },
      { meal: 'Day 2', item: 'Warm farro salad with roasted beets & olive oil' },
      { meal: 'Day 3', item: 'Grilled vegetable & white bean soup with sourdough' },
    ],
  },
]

export const FOOD_CATALOGUE = [
  { id: 'f-1', name: 'Organic Rolled Oats', category: 'Grains', calories: 150, protein: '5g', safety: 'Safe', note: 'Gluten-checked, nut-free facility' },
  { id: 'f-2', name: 'Wild Atlantic Salmon', category: 'Protein', calories: 210, protein: '23g', safety: 'Safe', note: 'Finfish; no shellfish contact' },
  { id: 'f-3', name: 'Calcium-Fortified Almond Yogurt', category: 'Dairy Alt', calories: 120, protein: '6g', safety: 'Safe', note: 'Lactose-free, fortified with vit D' },
  { id: 'f-4', name: 'Cold-Pressed Sesame Oil', category: 'Pantry', calories: 119, protein: '0g', safety: 'Caution', note: 'Verify peanut-free bottling line' },
  { id: 'f-5', name: 'Tri-Color Quinoa', category: 'Grains', calories: 185, protein: '7g', safety: 'Safe', note: 'Complete plant protein, high fiber' },
  { id: 'f-6', name: 'Roasted Peanut Butter', category: 'Spreads', calories: 190, protein: '8g', safety: 'Avoid', note: 'Contains severe allergen: Peanuts' },
  { id: 'f-7', name: 'Greek Yogurt (Full Fat)', category: 'Dairy', calories: 145, protein: '12g', safety: 'Caution', note: 'Contains lactose — use dairy-free swap' },
  { id: 'f-8', name: 'Cooked Tiger Prawns', category: 'Seafood', calories: 99, protein: '21g', safety: 'Avoid', note: 'Contains severe allergen: Shellfish' },
]

export const PROFESSIONAL_REVIEWS = [
  {
    id: 'rev-1',
    reviewer: 'Dr. Hannah Brooks, RD',
    specialty: 'Allergy & Clinical Dietetics',
    planName: 'Weekday Balance Plan (Week 51)',
    date: 'Scheduled 20 Dec 2026',
    status: 'Pending Review',
    summary: 'Follow-up check on peanut-free cooking oil substitution and weekly iron intake.',
  },
  {
    id: 'rev-2',
    reviewer: 'Samuel Ortiz, RD',
    specialty: 'Digestive & Intolerance Care',
    planName: 'Morning Energy Starter',
    date: 'Completed 02 Dec 2026',
    status: 'Needs Revision',
    summary: 'Swap regular yogurt on Tue/Thu breakfasts to calcium-fortified plant yogurt.',
  },
  {
    id: 'rev-3',
    reviewer: 'Dr. Hannah Brooks, RD',
    specialty: 'Allergy & Clinical Dietetics',
    planName: 'Mediterranean Anti-Inflammatory',
    date: 'Completed 06 Dec 2026',
    status: 'Approved',
    summary: 'All meals verified clear of severe and moderate triggers. Approved for 4-week rotation.',
  },
]
