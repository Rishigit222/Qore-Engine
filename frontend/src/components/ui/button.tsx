// Adapted from shadcn/ui (MIT), see licenses/shadcn-ui.txt.
import type { ComponentProps } from "react";
import { Slot } from "radix-ui";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";

const styles = cva(
  "inline-flex min-h-10 items-center justify-center gap-2 rounded-lg text-sm font-semibold transition-colors disabled:cursor-not-allowed",
  {
    variants: {
      variant: {
        default: "bg-primary text-primary-foreground hover:opacity-90 px-4",
        outline: "border border-control bg-card hover:bg-accent px-4",
        ghost: "hover:bg-accent text-muted-foreground px-3",
        link: "text-primary hover:underline underline-offset-4",
        icon: "size-10 hover:bg-accent",
      },
    },
    defaultVariants: { variant: "default" },
  },
);
export function Button({
  className,
  variant,
  asChild = false,
  ...props
}: ComponentProps<"button"> &
  VariantProps<typeof styles> & { asChild?: boolean }) {
  const Element = asChild ? Slot.Root : "button";
  return <Element className={cn(styles({ variant, className }))} {...props} />;
}
