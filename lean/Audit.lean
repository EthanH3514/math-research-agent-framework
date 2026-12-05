import Lean
import Lean.Replay

open Lean

private def allowedAxioms : NameSet :=
  ({} : NameSet).insert ``propext |>.insert ``Classical.choice |>.insert ``Quot.sound

private def auditAxioms (env : Environment) (decls : Array Name) : IO Unit := do
  let collect := decls.forM CollectAxioms.collect
  let (_, state) := (collect.run env).run {}
  let forbidden := state.axioms.filter (!allowedAxioms.contains ·)
  unless forbidden.isEmpty do
    throw <| IO.userError s!"forbidden axioms: {forbidden}"

private def replayModule (env : Environment) (data : ModuleData) : IO Environment := do
  unless !data.isModule && data.constNames == data.constants.map (·.name) do
    throw <| IO.userError "unexpected module artifact layout"
  let mut decls : Std.HashMap Name ConstantInfo := {}
  for info in data.constants do
    if info.isUnsafe || info.isPartial then
      throw <| IO.userError s!"unsafe or partial declaration: {info.name}"
    if let .axiomInfo _ := info then
      throw <| IO.userError s!"candidate or target declared an axiom: {info.name}"
    if decls.contains info.name then
      throw <| IO.userError s!"duplicate declaration: {info.name}"
    decls := decls.insert info.name info
  let result ← env.replay decls
  auditAxioms result data.constNames
  return result

def main (args : List String) : IO Unit := do
  let targetPath :: proofPath :: modules := args
    | throw <| IO.userError "usage: Audit.lean TARGET.olean PROOF.olean [IMPORT ...]"
  let imports := #[{ module := `Init : Import }] ++
    modules.toArray.map fun name => ({ module := name.toName } : Import)
  let (target, _) ← readModuleData targetPath
  let (proof, _) ← readModuleData proofPath
  unless target.imports == imports && proof.imports == imports do
    throw <| IO.userError s!"unexpected imports: target {target.imports}, candidate {proof.imports}, expected {imports}"
  unless target.constNames == #[`frozenTarget] do
    throw <| IO.userError "target must declare only frozenTarget"
  unless proof.constNames.contains `candidateProof do
    throw <| IO.userError "candidate must declare candidateProof"
  -- Read constants without running candidate initializers. Both artifacts replay
  -- into the same pinned base, independently of each other.
  let base ← importModules imports {} (trustLevel := 0) (loadExts := false)
  let targetEnv ← replayModule base target
  let proofEnv ← replayModule base proof
  let some (.defnInfo targetInfo) := targetEnv.find? `frozenTarget
    | throw <| IO.userError "frozenTarget must be a definition"
  let some (.thmInfo proofInfo) := proofEnv.find? `candidateProof
    | throw <| IO.userError "candidateProof must be a theorem"
  unless targetInfo.levelParams.isEmpty && targetInfo.type == mkSort .zero &&
    proofInfo.levelParams.isEmpty do
    throw <| IO.userError "target must be a closed Prop definition and candidate universe-monomorphic"
  -- Ask the kernel to type-check the candidate term at the frozen type.
  let bridge := Declaration.thmDecl {
    name := `independentFrozenTargetCheck
    levelParams := []
    type := targetInfo.value
    value := .const `candidateProof []
  }
  let .ok env := proofEnv.addDeclCore 0 bridge none
    | throw <| IO.userError "candidateProof type does not match the frozen target"
  let (_, state) := ((CollectAxioms.collect `independentFrozenTargetCheck).run env).run {}
  auditAxioms env #[`independentFrozenTargetCheck]
  IO.println s!"VERIFIED: frozen target matched; transitive axioms {state.axioms}"
