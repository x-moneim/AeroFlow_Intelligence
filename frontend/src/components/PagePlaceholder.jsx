import styles from './PagePlaceholder.module.css'

export default function PagePlaceholder({ title, children }) {
  return (
    <>
      <h1 className={styles.heading}>{title}</h1>
      <p className={styles.panel}>{children}</p>
    </>
  )
}
