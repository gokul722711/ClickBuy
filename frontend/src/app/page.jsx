import styles from "./page.module.css";

/**
 * Phase 1 foundation placeholder page.
 */
export default function HomePage() {
  return (
    <main className={styles.container}>
      <section className={styles.card}>
        <span className={styles.badge}>Phase 1 Foundation</span>
        <h1 className={styles.title}>ClickBuy Marketplace</h1>
        <p className={styles.subtitle}>
          Next.js App Router (JavaScript &amp; JSX) and CSS Modules skeleton is ready.
        </p>
      </section>
    </main>
  );
}
