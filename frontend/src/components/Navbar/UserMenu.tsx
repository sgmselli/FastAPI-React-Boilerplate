import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { ChevronDown, BookOpen, CreditCard, Settings, LogOut } from "lucide-react";

import { Avatar } from "../Avatar/Avatar";

interface UserMenuProps {
    name: string;
    initials: string;
}

const items = [
    { label: "Documentation", to: "/docs", icon: BookOpen },
    { label: "Membership", to: "/membership", icon: CreditCard },
    { label: "Settings", to: "/settings", icon: Settings },
    { label: "Logout", to: "/logout", icon: LogOut },
];

export const UserMenu: React.FC<UserMenuProps> = ({ name, initials }) => {

    const [open, setOpen] = useState(false);
    const menuRef = useRef<HTMLDivElement>(null);

    useEffect(() => {
        const handleClickOutside = (event: MouseEvent) => {
            if (menuRef.current && !menuRef.current.contains(event.target as Node)) {
                setOpen(false);
            }
        };
        document.addEventListener("mousedown", handleClickOutside);
        return () => document.removeEventListener("mousedown", handleClickOutside);
    }, []);

    return (
        <div className="relative" ref={menuRef}>
            <button
                onClick={() => setOpen((prev) => !prev)}
                className="flex items-center gap-2 px-3 py-1.5 rounded-lg text-color cursor-pointer hover:bg-gray-200/70 focus:outline-none focus-visible:ring-2 focus-visible:ring-gray-300 transition-colors"
            >
                <Avatar initials={initials} className="h-7 w-7 sm:mr-1.5" />
                <span className="max-sm:sr-only whitespace-nowrap">{name}</span>
                <ChevronDown className={`h-4 w-4 transition-transform ${open ? "rotate-180" : ""}`} />
            </button>

            {open && (
                <div className="absolute right-0 mt-2 w-40 rounded-lg border border-gray-200 surface-color-bg shadow-md overflow-hidden z-50">
                    {items.map(({ label, to, icon: Icon }) => (
                        <Link
                            key={to}
                            to={to}
                            onClick={() => setOpen(false)}
                            className="flex items-center gap-2 px-4 py-2 text-sm text-gray-700 hover:bg-gray-100"
                        >
                            <Icon className="h-4 w-4" />
                            {label}
                        </Link>
                    ))}
                </div>
            )}
        </div>
    );
};
