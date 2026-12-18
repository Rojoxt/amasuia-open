// Variantes compartidas: solo transform/opacity (compositor GPU — sin
// reflows). Todo below-fold usa whileInView + once para no re-animar.
export const stagger = {
  hidden: {},
  visible: { transition: { staggerChildren: 0.12 } },
}

export const item = {
  hidden: { opacity: 0, y: 24 },
  visible: {
    opacity: 1,
    y: 0,
    transition: { duration: 0.6, ease: [0.22, 1, 0.36, 1] },
  },
}
