type MascotPose = "wave" | "inspect" | "file";

interface MeshMascotProps {
  pose: MascotPose;
  className?: string;
}

/** The original MemoryMesh head and cape, with poses drawn for the landing page. */
export function MeshMascot({ pose, className }: MeshMascotProps) {
  return (
    <svg className={className} viewBox="168 140 750 750" fill="none" aria-hidden="true" focusable="false">
      <ellipse cx="521" cy="850" rx="230" ry="23" fill="#315b7d" opacity=".1" />
      <path fill="#121633" stroke="#121633" strokeWidth="13" strokeLinejoin="round" d="M434 629c-36 34-53 91-69 136-11 32-33 55-55 72 38 20 94 11 135-2 21 14 80 29 115 30 28 1 34-9 20-21l-12-12c33-4 88 4 119 0 21-3 21-18 5-28l-39-20c-1-35-13-71-25-105-13-36-72-61-99-67z" />
      {pose !== "wave" && (
        <path fill="#121633" stroke="#121633" strokeWidth="12" strokeLinejoin="round" d="M590 655c28 6 43 24 66 22 15-3 31-18 45-29 12-9 24-2 25 12 2 15-12 28-24 35-16 11-42 28-61 26-25-2-42-15-58-25z" />
      )}
      <path fill="#26344a" stroke="#121633" strokeWidth="13" strokeLinejoin="round" d="M441 633c-43 33-66 89-81 138-9 29-27 52-50 68 64 23 138 2 190-43 43-38 61-98 71-155-44 9-87 4-130-8z" />
      <path stroke="#3c69b2" strokeLinecap="round" strokeWidth="9" d="M478 648c-24 41-60 80-107 115m148-95c-25 62-88 122-155 145m195-162c-11 71-62 150-136 190m-11-171c25 32 53 72 95 95m-125-29c17 30 41 67 68 93m120-193c13 13 32 22 48 22" />
      <path fill="#26344a" d="m624 735 16-2 9 52-22-10z" />

      <path stroke="#121633" strokeWidth="42" strokeLinecap="round" strokeLinejoin="round" d="M568 322c7-48 28-105 53-148 10 35 21 72 29 103 21-23 52-57 79-75 6 58-9 126-30 174" />
      <path fill="#f1f1e6" stroke="#121633" strokeWidth="17" strokeLinecap="round" strokeLinejoin="round" d="M631 347c-41-35-109-39-157-30-65 12-105 48-126 99-26 61-9 131 28 169 41 43 98 61 158 58 64-3 129-30 152-60 17-23 13-52 7-82-9-47-16-91-39-125" />
      <path stroke="#121633" strokeWidth="48" strokeLinecap="round" strokeLinejoin="round" d="M306 422c-30-38-61-111-67-184 42 25 79 69 106 76 1-47 5-96 15-131 37 35 74 111 89 176" />
      {pose === "file" ? (
        <path stroke="#121633" strokeWidth="11" strokeLinecap="round" d="M479 542q23-35 46-4m92-12q20-33 43-5" />
      ) : (
        <>
          <ellipse cx="504" cy="540" rx={pose === "inspect" ? 22 : 26} ry="40" fill="#121633" transform="rotate(6 504 540)" />
          <ellipse cx="640" cy="524" rx="22" ry="39" fill="#121633" transform="rotate(12 640 524)" />
          <ellipse cx="512" cy="524" rx="7" ry="11" fill="#fffdf6" transform="rotate(-11 512 524)" />
          <circle cx="500" cy="563" r="6.5" fill="#fffdf6" />
          <ellipse cx="648" cy="507" rx="6" ry="10" fill="#fffdf6" />
          <circle cx="635" cy="546" r="5.5" fill="#fffdf6" />
        </>
      )}
      <path fill="#8eb6df" d="M441 587c7-14 27-18 39-10 8 6 8 15 2 19-11 5-34 2-41-9zm216-23c4-12 13-18 25-16 9 2 5 13-2 17-8 5-19 7-23-1z" />
      <path stroke="#121633" strokeLinecap="round" strokeWidth="9" d={pose === "inspect" ? "M551 587q13-8 25-3" : "M544 577q20 31 49-6"} />

      {pose === "wave" && (
        <>
          <g className="mm-mascot-waving-arm">
            <path fill="#121633" stroke="#121633" strokeWidth="13" strokeLinejoin="round" d="M608 647c42 8 79-8 101-44 12-19 14-40 17-61 3-18 17-28 30-19 11 6 13 20 8 37 10-18 25-24 36-18 13 8 12 21 0 35-9 10-18 13-27 21-17 46-53 83-101 99-27 8-50 2-66-12z" />
            <path stroke="#3c69b2" strokeWidth="8" strokeLinecap="round" d="M694 642l27 20m-49-9 23 25" />
          </g>
          <path stroke="#df7c3b" strokeWidth="9" strokeLinecap="round" d="M826 501q26 13 35 37m-12-69q31 14 47 40" />
          <path fill="#e8a255" d="M809 418l9 23 23 9-23 9-9 23-9-23-23-9 23-9z" />
        </>
      )}
      {pose === "inspect" && (
        <>
          <path stroke="#121633" strokeWidth="25" strokeLinecap="round" d="m762 566 67 104" />
          <path stroke="#9a5e34" strokeWidth="12" strokeLinecap="round" d="m767 572 57 91" />
          <circle cx="720" cy="510" r="73" fill="#b6d9f0" fillOpacity=".3" stroke="#121633" strokeWidth="12" />
          <circle cx="720" cy="510" r="63" stroke="#e8a255" strokeWidth="7" />
          <path stroke="#fffdf6" strokeWidth="8" strokeLinecap="round" d="M680 499q12-25 35-28m-26 65 13 11" />
          <path fill="#121633" d="M792 625c4-14 24-20 35-6 10 14 8 29-4 37-10 6-20 4-26-4-8-10-9-17-5-27z" />
        </>
      )}
      {pose === "file" && (
        <g transform="rotate(-10 758 692)">
          <path fill="#fff6e7" stroke="#121633" strokeWidth="11" strokeLinejoin="round" d="M662 641h36v-22h75v22h71v111H662z" />
          <path stroke="#9caec0" strokeWidth="7" strokeLinecap="round" d="M682 697h133m-133 24h97" />
          <path stroke="#bc6230" strokeWidth="7" strokeLinecap="round" strokeLinejoin="round" d="m694 669 11 11 20-23" />
          <path fill="#121633" d="M663 704c20-13 41-7 45 9 6 17-6 31-23 31-20-2-30-22-22-40zm176-2c-16-9-32-5-36 10-4 16 4 31 22 30 18-2 23-28 14-40z" />
        </g>
      )}
    </svg>
  );
}
