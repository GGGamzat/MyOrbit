import { ProfileForm } from './ProfileForm';

export function Onboarding({ today }: { today: string }) {
  return (
    <section className="onboarding" aria-labelledby="onboarding-title">
      <h2 id="onboarding-title">Добро пожаловать в MyOrbit</h2>
      <p>
        Это ваш личный кабинет: календарь, привычки и подборка реальных новостей. Расскажите о себе, чтобы настроить его под
        вас. Гороскоп, Таро и кубик на странице носят развлекательный характер.
      </p>
      <ProfileForm today={today} submitLabel="Начать" successMessage="Профиль создан. Добро пожаловать!" />
    </section>
  );
}