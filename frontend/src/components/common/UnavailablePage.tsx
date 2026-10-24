import { ShieldOff } from "lucide-react";

export function UnavailablePage({
  title,
  subtitle,
  description,
  bullets,
  testId,
}: {
  title: string;
  subtitle: string;
  description: string;
  bullets: string[];
  testId: string;
}) {
  return (
    <div className="space-y-4 p-5" data-testid={testId}>
      <div>
        <h1 className="text-[22px] font-semibold">{title}</h1>
        <p className="text-muted-foreground">{subtitle}</p>
      </div>
      <div className="surface flex flex-col items-center gap-3 p-10 text-center">
        <span className="grid size-12 place-items-center rounded-full bg-muted text-muted-foreground">
          <ShieldOff className="size-6" />
        </span>
        <div className="text-[14px] font-medium">Fonctionnalité indisponible</div>
        <p className="max-w-xl text-[12px] leading-relaxed text-muted-foreground">{description}</p>
        <ul className="mt-2 max-w-xl space-y-1.5 text-left text-[11.5px] text-muted-foreground">
          {bullets.map((bullet) => (
            <li key={bullet}>• {bullet}</li>
          ))}
        </ul>
        <p className="mt-2 text-[10.5px] text-muted-foreground">
          Aucune donnée simulée n'est affichée sur cette page.
        </p>
      </div>
    </div>
  );
}
