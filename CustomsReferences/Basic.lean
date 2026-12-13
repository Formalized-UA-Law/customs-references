/-
Links of a text to its own anchors.

The corpus keeps the links of the official page. A link has words («частиною
третьою статті 545») and an anchor, the paragraph the editors of the page tied
the words to. The words are the law; the anchor is markup. When the words name
one part and the anchor stands in another, either the text was renumbered and
the words were not, or the markup is wrong: the lists here say where to look,
and a person decides which it is.
-/

namespace CustomsReferences

inductive Kind where
  | article
  | bareArticle
  | part
  | point
  | several
  | other
deriving Repr, DecidableEq, BEq

inductive State where
  | inForce
  | excluded
  | absent
  | none
deriving Repr, DecidableEq, BEq

structure Ref where
  line : Nat
  source : Nat
  kind : Kind
  named : Nat
  state : State
  anchorAt : Nat
  anchorBody : Bool
  partNamed : Nat
  partAt : Nat
  counted : Bool
deriving Repr, DecidableEq

/-- The words of the link name an article. -/
def Ref.namesArticle (r : Ref) : Bool := r.kind == .article || r.kind == .bareArticle

/-- The words name an article that is excluded or that the text does not have. -/
def Ref.namesDead (r : Ref) : Bool := r.namesArticle && r.state != .inForce

/-- The words name an article in force, and the anchor stands in another article. -/
def Ref.anchorElsewhere (r : Ref) : Bool :=
  r.namesArticle && r.state == .inForce && r.anchorAt != r.named

/-- The words name one part, and the anchor stands in another part of the article named. -/
def Ref.partElsewhere (r : Ref) : Bool :=
  r.partNamed != 0 && r.partAt != 0 && r.anchorBody && r.partNamed != r.partAt &&
    (r.kind == .part || (r.kind == .article && r.anchorAt == r.named))

structure SelfRef where
  line : Nat
  article : Nat
  part : Nat
  point : Bool
  other : Bool
  found : Bool
deriving Repr, DecidableEq

/-- A reference whose words and anchor agree on the part is not reported. -/
theorem same_part_is_not_reported (r : Ref) (h : r.partNamed = r.partAt) : r.partElsewhere = false := by
  simp [Ref.partElsewhere, h]

end CustomsReferences
