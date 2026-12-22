@extends('master')

@section('title')
  <title>DiTenun WebApp - Forgot Password</title>
@endsection

@section('style')
  <style>
    @media (min-width: 767px) {
    .navbar {
      padding: .5rem 5rem
    }
    }
    @media (max-width: 375px) {
    .login-btn {
      display: none !important
    }
    }
    .nav-item, .nav-item:last-child {
    font-size: 18px;
    background: none;
    }
    @media (max-width: 768px) {
    .nav.custom-menu {
      display: none;
    }
    }
  </style>
@endsection

@section('content')
@include('auth.nav_bar')
<div class="middle-box text-center animated fadeInDown pb-5">
  <div class="p-5 bg-light rounded">
    <h3>Lupa Kata Sandi</h3>
    <p>Masukkan email yang terdaftar, panduan untuk mengubah kata sandi akan dikirimkan lewat email.</p>
    @if (session('status'))
    <div class="alert alert-success" role="alert">
      {{ session('status') }}
    </div>
    @endif
    <form class="m-t" role="form" method="POST" action="{{ route('password.email') }}">
      @csrf
      <div class="form-group">
        <input id="email" type="email" class="form-control @error('email') is-invalid @enderror" name="email" value="{{ old('email') }}" required autocomplete="email" autofocus placeholder="Email">
        @error('email')
          <span class="invalid-feedback" role="alert">
            <strong>{{ $message }}</strong>
          </span>
        @enderror
      </div>
      <div style="margin-bottom: 20px">
        <button type="submit" class="btn btn-primary full-width block m-b" style="margin: auto">Kirim</button>
      </div>
    </form>
    <p class="m-t"> <small>DiTenun WebApp &copy; 2020</small> </p>
  </div>
</div>
@endsection

@section('script')
  <script>
  $(document).ready(function() {
    $('body').addClass('auth-bg');
  });
  </script>
@endsection