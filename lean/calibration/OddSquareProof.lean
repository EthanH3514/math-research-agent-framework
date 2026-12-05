theorem candidateProof (n : Int) (odd : Odd n) : n ^ 2 % 8 = 1 := by
  have oddMod : n % 2 = 1 := by
    obtain ⟨k, hk⟩ := odd.exists_bit1
    omega
  have residues : n % 8 = 1 ∨ n % 8 = 3 ∨ n % 8 = 5 ∨ n % 8 = 7 := by
    omega
  rw [pow_two, Int.mul_emod]
  rcases residues with h | h | h | h <;> rw [h] <;> decide
