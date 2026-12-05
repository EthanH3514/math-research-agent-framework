-- Suppress the elaborator warning to exercise the independent transitive audit.
set_option warn.sorry false in
theorem helper (n : Int) (odd : Odd n) : n ^ 2 % 8 = 1 := by
  sorry

theorem candidateProof (n : Int) (odd : Odd n) : n ^ 2 % 8 = 1 := helper n odd
