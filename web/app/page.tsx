import LoginForm from "@/components/LoginForm";

export default function LoginPage() {
  return (
    <main className="login-page">
      <section className="login-card" aria-labelledby="login-title">
        <p className="login-brand">QuickBasket</p>
        <h1 className="login-title" id="login-title">
          Customer support chat
        </h1>
        <p className="login-hint">
          Log in with your customer ID and the last 4 digits of your phone
          number.
        </p>
        <LoginForm />
      </section>
    </main>
  );
}
